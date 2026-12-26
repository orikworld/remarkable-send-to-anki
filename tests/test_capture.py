"""Offline integration test. No tablet, user collection or network."""

import json
import os
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from export import export, page_number, pdf, validate

os.environ.update(
    QT_QPA_PLATFORM="offscreen", QML_XHR_ALLOW_FILE_READ="1", QML_XHR_ALLOW_FILE_WRITE="1"
)
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest

APP = QGuiApplication([])
DOC = "01234567-1234-1234-1234-123456789abc"
PAGE = "11234567-1234-1234-1234-123456789abc"


class Capture(unittest.TestCase):
    def export_snapshot(self, item, path):
        package = path / "snapshot.apkg"
        self.assertEqual(export([item, item], path, package), 1)
        return package

    def test_flow(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            patch = (Path(__file__).resolve().parents[1] / "remarkable" / "capture.qmd").read_text()
            inserts = [
                part.split("\n }\n END TRAVERSE")[0] for part in patch.split(" INSERT {")[1:]
            ]
            logic, action, prop, loader = inserts[0], inserts[1], inserts[5], inserts[6]
            code = logic
            self.assertNotIn("showNotification(", code)
            self.assertNotIn("Timer {", logic + action + prop + loader)
            if os.getenv("ANKI_COMPOSED"):
                text = Path(os.environ["ANKI_COMPOSED"]).read_text()
                start = text.index("property  var ankiPending")
                end = text.index("\n    }", text.index("function onSnippetCopied", start)) + 6
                code = text[start:end]
            code = code.replace(
                "file:///home/root/.local/share/send-to-anki/queue/", path.as_uri() + "/"
            )
            code = code.replace("Document.Pdf", "1").replace(
                "ArkTokens.NotificationBar.primary", "1"
            )
            code = (
                code.replace("Clipboard.Items", "1")
                .replace("Clipboard.", "clip.")
                .replace("target: Clipboard", "target: clip")
            )
            action = action.replace("ArkControls.NotificationBar.Divider", "Rectangle").replace(
                "ArkControls.NotificationBar.Button", "Button"
            )
            self.assertNotIn("anki.png", action)
            self.assertIn("anki.png", inserts[4])
            action = action.replace(
                "type: ArkTokens.NotificationBar.primary", "width: 2", 1
            ).replace("type: ArkTokens.NotificationBar.primary", "objectName: 'send'")
            (path / "TestBar.qml").write_text(
                """
import QtQuick
import QtQuick.Controls
Row {
    id: root
    signal cleared()
    Button { text: "Clear clipboard"; objectName: "clear"; onClicked: root.cleared() }
"""
                + prop
                + loader
                + "\n}"
            )
            fixture = (
                """
import QtQuick
import QtQuick.Controls
Item {
    id: root
    property int currentPage: 0
    property string currentPageId: "PAGE_UUID"
    property var document: ({id:"DOC_UUID", visibleName:"Test & Read", fileType:99})
    property bool clipboardNotificationVisible: false
    property string clipboardText: ""
    readonly property string snippetClipboardText: "Capture"
    QtObject {
        id: clip
        property bool hasItems: false
        property int lastCopiedType: 1
        signal itemsChanged()
    }
    TestBar {
        id: bar
        visible: root.clipboardNotificationVisible
        onCleared: { clip.hasItems = false; clip.itemsChanged(); root.clipboardNotificationVisible = false }
        ACTION_CODE
    }
    property QtObject sceneController: QtObject {
        property rect primaryContentRect: Qt.rect(-100, 0, 200, 400)
        signal snippetCopied(var items)
    }
    Rectangle {
        id: sceneView
        width: 200; height: 400; color: "white"; z: -1
        Rectangle { x: 50; y: 100; width: 100; height: 100; color: "red" }
        property Item viewport: sceneView
        function sceneToView(r) { return Qt.rect(r.x + 100, r.y, r.width, r.height) }
        property bool isCreatingSnippet: false
        property bool notePage: true
        property rect snippetCaptureFeedbackRect: Qt.rect(-50,100,100,100)
    }
    function selectBox() {
        sceneView.isCreatingSnippet = true
        sceneView.isCreatingSnippet = false
        clip.hasItems = true
        clip.itemsChanged()
        clipboardText = snippetClipboardText
        earlyItem = ankiPending
        sceneController.snippetCopied([1])
    }
    function click() { ankiSend() }
    function tapBeforePaint() {
        selectBox()
        ankiOffer(earlyItem)
        ankiSend()
    }
    property var earlyItem: null
    function replaceClipboard() { clipboardText = "Copy"; clip.itemsChanged() }
    function stopContext() { currentPage++ }
""".replace("ACTION_CODE", action)
                .replace("DOC_UUID", DOC)
                .replace("PAGE_UUID", PAGE)
                + code
                + "\n}"
            )
            engine = QQmlEngine()
            component = QQmlComponent(engine)
            component.setData(fixture.encode(), QUrl.fromLocalFile(str(path / "test.qml")))
            self.assertTrue(component.isReady(), component.errorString())
            root = component.create()
            self.assertIsNotNone(root)
            window = QQuickWindow()
            window.resize(900, 150)
            root.setParentItem(window.contentItem())
            window.show()
            root.selectBox()
            QTest.qWait(50)
            clear = root.findChild(QQuickItem, "clear")
            send = root.findChild(QQuickItem, "send")
            self.assertTrue(clear.isVisible() and send.isVisible())
            self.assertGreaterEqual(
                send.mapToScene(send.boundingRect().topLeft()).x(),
                clear.mapToScene(clear.boundingRect().topRight()).x(),
            )
            self.assertEqual(send.property("text"), "Anki")
            self.assertEqual(send.property("leftPadding"), send.property("rightPadding"))
            clear.clicked.emit()
            root.click()
            self.assertFalse(root.property("ankiAvailable"))
            root.selectBox()
            QTest.qWait(30)
            root.replaceClipboard()
            root.click()
            self.assertFalse(root.property("ankiAvailable"))
            root.selectBox()
            QTest.qWait(30)
            root.stopContext()
            root.click()
            QTest.qWait(25)
            self.assertFalse(list(path.glob("*.json")))
            root.setProperty("currentPage", 0)
            root.tapBeforePaint()
            self.assertEqual(root.property("ankiStatus"), "Saving...")
            root.click()
            for _ in range(100):
                QTest.qWait(10)
                if root.property("ankiStatus") != "Saving...":
                    break
            self.assertEqual(root.property("ankiStatus"), "Queued")
            QTest.qWait(100)
            queued = root.findChild(QQuickItem, "send")
            self.assertTrue(queued.isVisible() and queued.isEnabled())
            self.assertEqual(queued.property("text"), "Queued")
            queued.clicked.emit()
            self.assertFalse(root.property("clipboardNotificationVisible"))
            [file] = path.glob("*.json")
            item = json.loads(file.read_text())
            self.assertEqual(item["kind"], "image")
            with zipfile.ZipFile(self.export_snapshot(item, path)) as z:
                crop = pdf.Pixmap(z.read("0"))
                self.assertEqual((crop.width, crop.height), (100, 100))
                self.assertEqual(crop.pixel(50, 50)[:3], (255, 0, 0))
            item.pop("png")
            item.pop("kind")
            item.update(rect=[0.25, 0.25, 0.75, 0.5], aspect=0.5)
            validate(item)
            content = {"cPages": {"pages": [{"id": PAGE, "redir": {"value": 1}}]}}
            (path / (DOC + ".content")).write_text(json.dumps(content))
            with pdf.open() as book:
                book.new_page(width=200, height=400)
                page = book.new_page(width=200, height=400)
                page.draw_rect((50, 100, 150, 200), color=(1, 0, 0), fill=(1, 0, 0))
                book.set_metadata({"author": "Test Author"})
                book.save(path / (DOC + ".pdf"))
            package = path / "test.apkg"
            self.assertEqual(export([item, item], path, package), 1)
            with zipfile.ZipFile(package) as z:
                db = sqlite3.connect(":memory:")
                db.deserialize(z.read("collection.anki2"))
                [fields] = db.execute("select flds from notes").fetchone()
                self.assertIn("Test &amp; Read<br>Test Author<br>PDF · p. 2", fields)
                self.assertIn(json.loads(z.read("media"))["0"], fields)
                image = pdf.Pixmap(z.read("0"))
                self.assertEqual((image.width, image.height), (300, 300))
                self.assertEqual(image.pixel(150, 150), (255, 0, 0))
                db.close()
            with self.assertRaises(ValueError):
                page_number(content, dict(item, pageId=DOC))
            with self.assertRaises(ValueError):
                export([dict(item, aspect=1)], path, path / "wrong.apkg")
            window.close()
            root.deleteLater()
            QTest.qWait(5)


class TextMenu(unittest.TestCase):
    def test_checkmark_closes_only_the_saved_selection(self):
        patch = (Path(__file__).resolve().parents[1] / "remarkable" / "capture.qmd").read_text()
        section = patch.split("AFFECT /qml/device/view/documentview/PdfTextSelectionHandler.qml")[1]
        logic = section.split(" INSERT {")[1].split("\n }\n END TRAVERSE")[0]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            logic = logic.replace(
                "file:///home/root/.local/share/send-to-anki/queue/", path.as_uri() + "/"
            )
            fixture = (
                """import QtQuick
Item {
    id: root
    signal close()
    property string selectedText: "first"
    property int closed: 0
    onClose: closed++
"""
                + logic
                + "\n}"
            )
            engine = QQmlEngine()
            component = QQmlComponent(engine)
            component.setData(fixture.encode(), QUrl())
            self.assertTrue(component.isReady(), component.errorString())
            root = component.create()
            root.setProperty("sourceDocument", {"id": DOC, "visibleName": "Test"})
            root.setProperty("sourcePageId", PAGE)
            root.setProperty("sourcePageIndex", 0)
            root.sendSelectionToAnki()
            QTest.qWait(350)
            self.assertEqual(root.property("ankiQueueState"), 2)
            self.assertEqual(root.property("closed"), 0)
            [entry] = path.glob("*.json")
            item = json.loads(entry.read_text())
            validate(item)
            self.assertEqual(item["text"], "first")
            QTest.qWait(1450)
            self.assertEqual(root.property("closed"), 1)
            root.setProperty("selectedText", "second")
            root.sendSelectionToAnki()
            QTest.qWait(250)
            self.assertEqual(root.property("ankiQueueState"), 2)
            root.setProperty("selectedText", "third")
            QTest.qWait(1600)
            self.assertEqual(root.property("closed"), 1)


if __name__ == "__main__":
    unittest.main()
