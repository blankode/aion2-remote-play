import unittest
from reports import *
class Tests(unittest.TestCase):
    def test_padding(self):
        report=keyboard(2,[4,5])
        self.assertEqual(report,bytes([1,2,0,4,5,0,0,0,0]))
        self.assertEqual(len(envelope(report)),65)
        self.assertEqual(envelope(report)[:11],bytes([64,9])+report)
    def test_mouse(self):
        self.assertEqual(relative(17,-2,3,-1,1),bytes([3,17,254,255,3,0,255,1]))
        self.assertEqual(absolute(4,32767,0,-1),bytes([4,4,255,127,0,0,255]))
    def test_keys(self):
        self.assertEqual(usage(0x1e),4)
        self.assertEqual(usage(0x1d,True),0xe4)
        self.assertEqual(usage(0x57),0x44)
        self.assertEqual(keyboard(0,range(4,11))[3:],bytes([1]*6))
    def test_coordinates(self):
        self.assertEqual(coordinate(1919,1920),32767)
        self.assertEqual(coordinate(-5,1920),0)
if __name__=='__main__': unittest.main()
