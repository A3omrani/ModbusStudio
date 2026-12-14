import unittest, threading, struct
import engine as e
class Reply:
    def __init__(self, vals=None, exception=None): self.registers=vals or [];self.bits=vals or [];self.exception_code=exception
    def isError(self):return self.exception_code is not None
class Fake:
    def __init__(self):self.closed=False;self.calls=[]
    def connect(self):return True
    def close(self):self.closed=True
    def read_holding_registers(self, address, *, count, device_id):
        self.calls.append((address,count,device_id));return Reply([0x3f80,0][:count]) if device_id==1 else Reply(exception=2) if device_id==2 else None
    read_input_registers=read_holding_registers
    def read_coils(self,address,*,count,device_id):return Reply([True,False,True])
    read_discrete_inputs=read_coils
class Tests(unittest.TestCase):
    def test_decode(self):
        self.assertEqual(e.decode([0xffff],'INT16'),-1)
        self.assertEqual(e.decode([0x1234,0x5678],'UINT32'),0x12345678)
        self.assertEqual(e.decode([0x5678,0x1234],'UINT32','Big','Little'),0x12345678)
        self.assertEqual(e.decode([0x3412,0x7856],'UINT32','Little','Big'),0x12345678)
        self.assertEqual(e.decode([0x7856,0x3412],'UINT32','Little','Little'),0x12345678)
        self.assertEqual(e.decode([0x3f80,0],'FLOAT32'),1.)
        self.assertEqual(e.decode([0x3ff0,0,0,0],'FLOAT64'),1.)
        self.assertEqual(e.decode([0xffff]*4,'INT64'),-1)
        with self.assertRaises(ValueError):e.decode([1],'FLOAT32')
    def test_crc(self):
        self.assertEqual(e.crc16(b'123456789'),0x4b37)
        self.assertTrue(e.crc_ok(bytes.fromhex('01 03 00 00 00 0A C5 CD')))
        self.assertFalse(e.crc_ok(bytes.fromhex('01 03 00 00 00 0A C5 00')))
    def test_read(self):
        c=Fake();self.assertEqual(e.read(c,3,1,0,2),('OK',[0x3f80,0],''));self.assertEqual(e.read(c,3,2,0,1)[0],'Exception');self.assertEqual(e.read(c,3,3,0,1)[0],'No response');self.assertEqual(e.read(c,1,1,0,2)[1],[True,False]);self.assertEqual(e.read(c,2,1,0,1)[1],[True]);self.assertEqual(e.read(c,4,1,0,1)[0],'OK')
        with self.assertRaises(ValueError):e.read(c,6,1,0,1)
        with self.assertRaises(ValueError):e.read(c,3,1,65535,2)
    def setup_fake(self):
        self.events=[];self.clients=[];self.cfg=dict(mode='RTU',baud=19200,parity='N',stop=1)
    def emit(self,k,v):self.events.append((k,v))
    def factory(self,cfg,emit):c=Fake();self.clients.append(c);return c
    def test_scan(self):
        self.setup_fake();e.scan(self.cfg,dict(first=1,last=3,fc=3,address=0,auto=True,bauds=[9600,19200],parities=['N'],stops=[1],delay=0),self.emit,threading.Event(),self.factory)
        self.assertEqual(len([v for k,v in self.events if k=='device']),4);self.assertEqual(len(self.clients),2);self.assertTrue(all(c.closed for c in self.clients))
    def test_scan_cancel(self):
        self.setup_fake();stop=threading.Event();stop.set();e.scan(self.cfg,dict(first=1,last=3,fc=3,address=0,auto=False,delay=0),self.emit,stop,self.factory);self.assertEqual(self.clients,[])
    def test_explore(self):
        self.setup_fake();e.explore(self.cfg,dict(first=0,last=2,fc=3,unit=1,delay=0),self.emit,threading.Event(),self.factory);self.assertEqual(len([v for k,v in self.events if k=='register']),3);self.assertTrue(self.clients[0].closed)
    def test_monitor(self):
        self.setup_fake();e.monitor(self.cfg,dict(fc=3,kind='FLOAT32',unit=1,address=0,byte='Big',word='Big',scale=10,offset=2,interval=1,once=True),self.emit,threading.Event(),self.factory);self.assertEqual(self.events[0][1][5],12);self.assertTrue(self.clients[0].closed)
if __name__=='__main__':unittest.main()
