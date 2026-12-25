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

APP = QGuiApplication([])
DOC = '01234567-1234-1234-1234-123456789abc'
PAGE = '11234567-1234-1234-1234-123456789abc'

class Capture(unittest.TestCase):
    def test_flow(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            code = Path(__file__).with_name('capture.qmd').read_text().split(' INSERT {')[1].split('\n }\n END TRAVERSE')[0]
            if os.getenv("ANKI_COMPOSED"):
                text = Path(os.environ["ANKI_COMPOSED"]).read_text()
                start = text.index('property  var ankiPending')
                end = text.index('\n    }',text.index('function onSnippetCopied',start))+6
                code = text[start:end]
            code = code.replace('file:///home/root/.local/share/send-to-anki/queue/',path.as_uri()+'/')
            code = code.replace('Document.Pdf','1').replace('ArkTokens.NotificationBar.primary','1')
            fixture = """
import QtQuick
Item {
    id: root
    property int currentPage: 0
    property string currentPageId: "PAGE_UUID"
    property var document: ({id:"DOC_UUID", visibleName:"Test & Read", fileType:1})
    property var info: null
    property int durationMs: 0
    function showNotification(data, time) { info = data; durationMs = time }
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
        sceneController.snippetCopied([1])
    }
    function click() { info.onClicked() }
    function stopContext() { currentPage++ }
""".replace('DOC_UUID',DOC).replace('PAGE_UUID',PAGE)+code+'\n}'
            engine = QQmlEngine()
            component = QQmlComponent(engine)
            component.setData(fixture.encode(),QUrl('file:///test.qml'))
            self.assertTrue(component.isReady(),component.errorString())
            root = component.create()
            self.assertIsNotNone(root)
            root.selectBox()
            QTest.qWait(50)
            self.assertEqual(root.property('info').toVariant()['action'],'Send to Anki')
            self.assertEqual(root.property('durationMs'),4000)
            root.stopContext()
            root.click()
            QTest.qWait(25)
            self.assertFalse(list(path.glob('*.json')))
            root.setProperty('currentPage',0)
            root.selectBox()
            QTest.qWait(50)
            root.click()
            root.click()
            for _ in range(100):
                QTest.qWait(10)
                if root.property('info').toVariant()['message'] != 'PDF selection': break
            self.assertEqual(root.property('info').toVariant()['message'],'Queued for Anki')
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
            root.deleteLater()
            QTest.qWait(5)

if __name__ == '__main__':
    unittest.main()
