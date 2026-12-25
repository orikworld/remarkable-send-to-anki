"""Offline integration test. No tablet, user collection or network."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import zipfile
import unittest
from export import export, pdf, validate, page_number
os.environ.update(QT_QPA_PLATFORM='offscreen',QML_XHR_ALLOW_FILE_READ='1',QML_XHR_ALLOW_FILE_WRITE='1')
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent
from PySide6.QtTest import QTest
from PySide6.QtQuick import QQuickItem, QQuickWindow

APP = QGuiApplication([])
DOC = '01234567-1234-1234-1234-123456789abc'
PAGE = '11234567-1234-1234-1234-123456789abc'

class Capture(unittest.TestCase):
    def test_flow(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            patch = Path(__file__).with_name('capture.qmd').read_text()
            inserts = [part.split('\n }\n END TRAVERSE')[0]
                       for part in patch.split(' INSERT {')[1:]]
            logic, action, prop, loader = inserts[0], inserts[1], inserts[5], inserts[6]
            code = logic
            self.assertNotIn("showNotification(", code)
            self.assertNotIn("Timer {", patch)
            if os.getenv("ANKI_COMPOSED"):
                text = Path(os.environ["ANKI_COMPOSED"]).read_text()
                start = text.index('property  var ankiPending')
                end = text.index('\n    }',text.index('function onSnippetCopied',start))+6
                code = text[start:end]
            code = code.replace('file:///home/root/.local/share/send-to-anki/queue/',path.as_uri()+'/')
            code = code.replace('Document.Pdf','1').replace('ArkTokens.NotificationBar.primary','1')
            code = code.replace("Clipboard.Items", "1").replace("Clipboard.", "clip.").replace("target: Clipboard", "target: clip")
            action = action.replace("ArkControls.NotificationBar.Divider", "Rectangle").replace("ArkControls.NotificationBar.Button", "Button")
            action = action.replace("file:///home/root/.local/share/send-to-anki/anki.png",
                                    Path(__file__).with_name("anki.png").as_uri())
            action = action.replace("type: ArkTokens.NotificationBar.primary", "width: 2",1).replace("type: ArkTokens.NotificationBar.primary","objectName: 'send'")
            (path/'TestBar.qml').write_text("""
import QtQuick
import QtQuick.Controls
Row {
    id: root
    signal cleared()
    Button { text: "Clear clipboard"; objectName: "clear"; onClicked: root.cleared() }
""" + prop + loader + "\n}")
            fixture = """
import QtQuick
import QtQuick.Controls
Item {
    id: root
    property int currentPage: 0
    property string currentPageId: "PAGE_UUID"
    property var document: ({id:"DOC_UUID", visibleName:"Test & Read", fileType:1})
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
    QtObject {
        id: sceneView
        property bool isCreatingSnippet: false
        property bool notePage: false
        property rect snippetCaptureFeedbackRect: Qt.rect(-50,100,100,100)
    }
    function selectBox() {
        sceneView.isCreatingSnippet = true
        sceneView.isCreatingSnippet = false
        clip.hasItems = true
        clip.itemsChanged()
        clipboardText = snippetClipboardText
        sceneController.snippetCopied([1])
    }
    function click() { ankiSend() }
    function replaceClipboard() { clipboardText = "Copy"; clip.itemsChanged() }
    function stopContext() { currentPage++ }
""".replace("ACTION_CODE",action).replace('DOC_UUID',DOC).replace('PAGE_UUID',PAGE)+code+'\n}'
            engine = QQmlEngine()
            component = QQmlComponent(engine)
            component.setData(fixture.encode(),QUrl.fromLocalFile(str(path/'test.qml')))
            self.assertTrue(component.isReady(),component.errorString())
            root = component.create()
            self.assertIsNotNone(root)
            window = QQuickWindow()
            window.resize(900,150)
            root.setParentItem(window.contentItem())
            window.show()
            root.selectBox()
            QTest.qWait(50)
            clear = root.findChild(QQuickItem, 'clear')
            send = root.findChild(QQuickItem, 'send')
            self.assertTrue(clear.isVisible() and send.isVisible())
            self.assertGreaterEqual(send.mapToScene(send.boundingRect().topLeft()).x(),
                                    clear.mapToScene(clear.boundingRect().topRight()).x())
            self.assertEqual(send.property('text'),'Anki')
            logo = send.findChild(QQuickItem, 'ankiLogo')
            self.assertTrue(logo.isVisible() and logo.width() > 0)
            self.assertGreater(logo.property("sourceSize").width(), 0)
            self.assertAlmostEqual(logo.x(), send.width() - send.property("leftPadding") - send.property("implicitContentWidth"))
            clear.clicked.emit()
            root.click()
            self.assertFalse(root.property('ankiAvailable'))
            root.selectBox()
            QTest.qWait(30)
            root.replaceClipboard()
            root.click()
            self.assertFalse(root.property('ankiAvailable'))
            root.selectBox()
            QTest.qWait(30)
            root.stopContext()
            root.click()
            QTest.qWait(25)
            self.assertFalse(list(path.glob('*.json')))
            root.setProperty('currentPage',0)
            root.selectBox()
            QTest.qWait(50)
            root.setProperty('ankiStatus', 'Retry')
            self.assertTrue(root.findChild(QQuickItem,'send').isEnabled())
            root.findChild(QQuickItem,'send').clicked.emit()
            root.click()
            for _ in range(100):
                QTest.qWait(10)
                if root.property('ankiStatus') != 'Saving...': break
            self.assertEqual(root.property('ankiStatus'),'Queued')
            self.assertFalse(root.property("clipboardNotificationVisible"))
            [file] = path.glob('*.json')
            item = json.loads(file.read_text())
            self.assertTrue(file.read_text().startswith('{"version":1,"serial":'))
            self.assertEqual(item['rect'],[.25,.25,.75,.5])
            validate(item)
            content = {'cPages':{'pages':[{'id':PAGE,'redir':{'value':1}}]}}
            (path/(DOC+'.content')).write_text(json.dumps(content))
            with pdf.open() as book:
                book.new_page(width=200,height=400)
                page = book.new_page(width=200,height=400)
                page.draw_rect((50,100,150,200),color=(1,0,0),fill=(1,0,0))
                book.set_metadata({'author':'Test Author'})
                book.save(path/(DOC+'.pdf'))
            package = path/'test.apkg'
            self.assertEqual(export([item,item],path,package),1)
            with zipfile.ZipFile(package) as z:
                db = sqlite3.connect(':memory:')
                db.deserialize(z.read('collection.anki2'))
                [fields] = db.execute('select flds from notes').fetchone()
                self.assertIn('Test &amp; Read<br>Test Author<br>PDF · p. 2',fields)
                self.assertIn(json.loads(z.read('media'))['0'],fields)
                image = pdf.Pixmap(z.read('0'))
                self.assertEqual((image.width,image.height),(300,300))
                self.assertEqual(image.pixel(150,150),(255,0,0))
                db.close()
            with self.assertRaises(ValueError):
                page_number(content,dict(item,pageId=DOC))
            with self.assertRaises(ValueError):
                export([dict(item,aspect=1)],path,path/'wrong.apkg')
            window.close()
            root.deleteLater()
            QTest.qWait(5)

if __name__ == '__main__':
    unittest.main()
