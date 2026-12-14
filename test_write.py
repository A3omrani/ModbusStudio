import unittest, threading
import engine as e
class Reply:
    def __init__(self,values=(),code=None):self.registers=list(values);self.bits=list(values);self.exception_code=code
    def isError(self):return self.exception_code is not None
class Fake:
    def __init__(self,mode='ok'):self.mode=mode;self.calls=[];self.closed=False;self.vals=[]
    def connect(self):return True
    def close(self):self.closed=True
    def put(self,fc,address,value,device_id):
        self.calls.append((fc,address,list(value) if isinstance(value,list) else value,device_id));self.vals=list(value) if isinstance(value,list) else [value]
        if self.mode=='timeout':return None
        if self.mode=='exception':return Reply(code=2)
        r=Reply(self.vals);r.function_code=fc;r.dev_id=device_id;r.address=address;r.count=len(self.vals)
        if self.mode=='bad_ack':r.address+=1
        if self.mode=='pad_coils' and isinstance(value,list): value.extend([False]*6)
        return r
    def write_coil(self,a,v,*,device_id):return self.put(5,a,v,device_id)
    def write_register(self,a,v,*,device_id):return self.put(6,a,v,device_id)
    def write_coils(self,a,v,*,device_id):return self.put(15,a,v,device_id)
    def write_registers(self,a,v,*,device_id):return self.put(16,a,v,device_id)
    def read_holding_registers(self,a,*,count,device_id):return Reply([0]*count if self.mode=='different' else self.vals)
    read_coils=read_holding_registers
class WriteTests(unittest.TestCase):
    def test_roundtrip(self):
        for k,v in [('UINT16',65535),('INT16',-5),('UINT32',0x12345678),('INT32',-9999),('UINT64',2**64-1),('INT64',-2**63),('FLOAT32',1.25),('FLOAT64',-1.25)]:
            for b in ('Big','Little'):
                for w in ('Big','Little'):self.assertEqual(e.decode(e.encode(v,k,b,w),k,b,w),v)
    def test_parse(self):
        self.assertEqual(e.parse_write(16,'0x1234, 65535'),[0x1234,65535]);self.assertEqual(e.parse_write(15,'ON,0,true'),[True,False,True]);self.assertEqual(e.parse_write(16,'1.0','FLOAT32'),[0x3f80,0])
    def test_validation(self):
        for args in [(6,'65536'),(6,'1,2'),(6,'1.0','FLOAT32'),(5,'3'),(16,'1,,2'),(16,'nan','FLOAT32')]:
            with self.assertRaises((ValueError,OverflowError, __import__('struct').error)):e.parse_write(*args)
        with self.assertRaises(ValueError):e.validate_write(16,1,65535,[1,2])
        with self.assertRaises(ValueError):e.validate_write(6,0,1,[1])
    def run_write(self,fc,vals,mode='ok',verify=True,stopped=False):
        c=Fake(mode);events=[];stop=threading.Event()
        if stopped:stop.set()
        e.write_operation(dict(mode='RTU',port='COM3'),dict(fc=fc,unit=1,address=12,values=vals,verify=verify),lambda k,v:events.append((k,v)),stop,lambda cfg,emit:c)
        return c, [v for k,v in events if k=='write']
    def test_all_functions(self):
        for fc,v in [(5,[True]),(6,[3]),(15,[True,False]),(16,[4,5])]:
            c,rows=self.run_write(fc,v);self.assertEqual(c.calls,[(fc,12,v[0] if fc in (5,6) else v,1)]);self.assertEqual(rows[0][6],'Verified');self.assertTrue(c.closed)
    def test_timeout_no_retry(self):
        c,rows=self.run_write(6,[3],'timeout');self.assertEqual(len(c.calls),1);self.assertEqual(rows[0][6],'Unconfirmed')
    def test_exception(self):
        c,rows=self.run_write(6,[3],'exception');self.assertEqual(rows[0][6],'Device exception')
    def test_mismatch(self):
        c,rows=self.run_write(6,[3],'different');self.assertEqual(rows[0][6],'Read-back differs')
    def test_no_verify(self):
        c,rows=self.run_write(6,[3],verify=False);self.assertEqual(rows[0][6],'Acknowledged')
    def test_cancel(self):
        c,rows=self.run_write(6,[3],stopped=True);self.assertEqual(c.calls,[]);self.assertEqual(rows,[])

    def test_bad_ack(self):
        c,rows=self.run_write(6,[3],'bad_ack');self.assertEqual(rows[0][6],'Unconfirmed');self.assertEqual(len(c.calls),1)
    def test_coil_padding_does_not_change_requested_values(self):
        values=[True,False]
        c,rows=self.run_write(15,values,'pad_coils');self.assertEqual(values,[True,False]);self.assertEqual(rows[0][6],'Verified')

    def test_actual_pymodbus_response_types(self):
        from pymodbus.pdu.bit_message import WriteSingleCoilResponse, WriteMultipleCoilsResponse
        from pymodbus.pdu.register_message import WriteSingleRegisterResponse, WriteMultipleRegistersResponse
        for fc,values,reply in [
            (5,[True],WriteSingleCoilResponse(dev_id=1,address=12,bits=[True])),
            (6,[42],WriteSingleRegisterResponse(dev_id=1,address=12,registers=[42])),
            (15,[True,False],WriteMultipleCoilsResponse(dev_id=1,address=12,count=2)),
            (16,[1,2],WriteMultipleRegistersResponse(dev_id=1,address=12,count=2))]:
            self.assertTrue(e.valid_write_ack(reply,fc,1,12,values))
            self.assertFalse(e.valid_write_ack(reply,fc,2,12,values))
            self.assertFalse(e.valid_write_ack(reply,fc,1,13,values))
