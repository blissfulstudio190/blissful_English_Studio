import json
import unittest
from studio_reader_bookmarks import update_bookmarks

class ReaderBookmarksTests(unittest.TestCase):
    def setUp(self):
        self.row={'pages':json.dumps([{'page':1,'text':'😀 Hello world'},{'page':2,'text':'Second page'}]),'bookmarks':'[]'}
    def test_idempotence_utf16_and_order(self):
        for bad in [-1,1,999,False]:
            with self.assertRaises(ValueError):
                update_bookmarks(self.row,'bookmark',{'page':1,'offset':bad})
        data={'page':2,'offset':0}
        saved=update_bookmarks(self.row,'bookmark',data)
        self.row['bookmarks']=json.dumps(saved)
        self.assertEqual(update_bookmarks(self.row,'bookmark',data),saved)
        saved=update_bookmarks(self.row,'bookmark',{'page':1,'offset':3})
        self.assertEqual([b['title'] for b in saved],['Hello world','Second page'])
        self.row['bookmarks']=json.dumps(saved)
        self.assertEqual(update_bookmarks(self.row,'delete_bookmark',{'bookmark_id':saved[0]['id']}),[saved[1]])
        with self.assertRaises(LookupError):
            update_bookmarks(self.row,'delete_bookmark',{'bookmark_id':'wrong'})

if __name__=='__main__':unittest.main()
