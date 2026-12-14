"""Read/write Modbus operations. All addresses are zero-based."""
import struct, time, itertools
from datetime import datetime
from dataclasses import dataclass

FUNCTIONS = {1:'read_coils',2:'read_discrete_inputs',3:'read_holding_registers',4:'read_input_registers'}
FORMATS = {'UINT16':('H',1),'INT16':('h',1),'UINT32':('I',2),'INT32':('i',2),'FLOAT32':('f',2),'UINT64':('Q',4),'INT64':('q',4),'FLOAT64':('d',4)}
def stamp(): return datetime.now().isoformat(timespec='milliseconds')
def decode(words, kind, byte_order='Big', word_order='Big'):
    fmt,n=FORMATS[kind]
    if len(words)!=n: raise ValueError(f'{kind} needs {n} words')
    words=list(words)
    if word_order=='Little': words.reverse()
    chunks=[int(w).to_bytes(2,'big') for w in words]
    if byte_order=='Little': chunks=[b[::-1] for b in chunks]
    return struct.unpack('>'+fmt,b''.join(chunks))[0]
def crc16(data):
    crc=0xffff
    for b in data:
        crc ^= b
        for _ in range(8): crc=(crc>>1)^0xa001 if crc&1 else crc>>1
    return crc

def crc_ok(data): return len(data)>=4 and crc16(data[:-2])==int.from_bytes(data[-2:],'little')
def validate_range(start,end,minimum=0,maximum=65535):
    if not minimum<=start<=end<=maximum: raise ValueError(f'Range must be {minimum}..{maximum}, start <= end')

def make_client(cfg, emit):
    from pymodbus.client import ModbusSerialClient, ModbusTcpClient
    def trace(sending,data):
        emit('frame',(stamp(),'TX' if sending else 'RX',cfg['mode'],data.hex(' ').upper(), ''))
        return data
    common=dict(timeout=cfg['timeout'],retries=0,trace_packet=trace)
    if cfg['mode']=='RTU':
        return ModbusSerialClient(cfg['port'],baudrate=cfg['baud'],parity=cfg['parity'],stopbits=cfg['stop'],bytesize=8,**common)
    return ModbusTcpClient(cfg['host'],port=cfg['tcp_port'],**common)

def read(client,fc,unit,address,count):
    if fc not in FUNCTIONS: raise ValueError('Only read functions 01–04 are supported')
    validate_range(address,address+count-1)
    if not 1<=unit<=247 or not 1<=count<=(2000 if fc<3 else 125): raise ValueError('Invalid unit/count')
    try:
        r=getattr(client,FUNCTIONS[fc])(address,count=count,device_id=unit)
    except (OSError,TimeoutError) as e: return 'No response',[],str(e)
    except Exception as e:
        from pymodbus.exceptions import ModbusIOException, ConnectionException
        if isinstance(e,(ModbusIOException,ConnectionException)): return 'No response',[],str(e)
        raise
    if r is None: return 'No response',[],''
    if r.isError():
        code=getattr(r,'exception_code',None)
        return ('Exception' if code is not None else 'No response'),[],f'Modbus exception {code}' if code is not None else str(r)
    vals=list(r.bits if fc<3 else r.registers)[:count]
    if len(vals)!=count: return 'Invalid response',[],'Unexpected value count'
    return 'OK',vals,''

def scan(cfg, args, emit, stop, factory=make_client):
    validate_range(args['first'],args['last'],1,247)
    profiles=[(cfg['baud'],cfg['parity'],cfg['stop'])]
    if cfg['mode']=='RTU' and args['auto']:
        profiles=list(itertools.product(args['bauds'],args['parities'],args['stops']))
    total=len(profiles)*(args['last']-args['first']+1); done=0; found=0
    for baud,parity,sbits in profiles:
        if stop.is_set(): break
        c=factory(dict(cfg,baud=baud,parity=parity,stop=sbits),emit)
        try:
            if not c.connect(): raise RuntimeError('Cannot open connection')
            for unit in range(args['first'],args['last']+1):
                if stop.is_set(): break
                status,vals,detail=read(c,args['fc'],unit,args['address'],1)
                done+=1
                if status in ('OK','Exception'):
                    found+=1; emit('device',(unit,baud if cfg['mode']=='RTU' else '',parity if cfg['mode']=='RTU' else '',sbits if cfg['mode']=='RTU' else '',status,str(vals[0]) if vals else detail))
                emit('progress',(done,total,f'{done}/{total} probes | {found} responses'))
                if stop.wait(args['delay']/1000): break
        finally: c.close()
    emit('status',f'Scan ended: {found} responding unit/settings combinations')

def explore(cfg,args,emit,stop,factory=make_client):
    validate_range(args['first'],args['last']); c=factory(cfg,emit)
    try:
        if not c.connect(): raise RuntimeError('Cannot open connection')
        total=args['last']-args['first']+1
        for addr in range(args['first'],args['last']+1):
            if stop.is_set(): break
            status,vals,detail=read(c,args['fc'],args['unit'],addr,1)
            v=vals[0] if vals else None
            emit('register',(addr,status,'' if v is None else int(v),'' if v is None else f'0x{int(v):04X}',detail))
            emit('progress',(addr-args['first']+1,total,f'Address {addr}'))
            if stop.wait(args['delay']/1000): break
    finally: c.close()

def monitor(cfg,args,emit,stop,factory=make_client):
    fc=args['fc']; kind=args['kind']; count=1 if fc<3 else FORMATS[kind][1]
    c=factory(cfg,emit)
    try:
        if not c.connect(): raise RuntimeError('Cannot open connection')
        while not stop.is_set():
            t=time.monotonic(); status,vals,detail=read(c,fc,args['unit'],args['address'],count)
            value=None
            if status=='OK':
                raw=int(vals[0]) if fc<3 else decode(vals,kind,args['byte'],args['word'])
                value=raw if args['scale']==1 and args['offset']==0 else raw*args['scale']+args['offset']
            emit('sample',(stamp(),args['unit'],fc,args['address'],status,value,' '.join(f'{int(v):04X}' for v in vals),detail))
            if args.get('once'): break
            if stop.wait(max(0,args['interval']-(time.monotonic()-t))): break
    finally: c.close()

def sniff(cfg,args,emit,stop):
    """Best-effort passive serial capture, never writes. USB timing is not exact."""
    import serial
    char_time=(1+8+(cfg['parity']!='N')+cfg['stop'])/cfg['baud']
    gap=max(0.00175,3.5*char_time) if cfg['baud']>19200 else 3.5*char_time
    with serial.Serial(cfg['port'],cfg['baud'],parity=cfg['parity'],stopbits=cfg['stop'],timeout=0) as s:
        buf=bytearray(); last=time.monotonic()
        def flush():
            if buf:
                emit('frame',(stamp(),'PASSIVE','RTU',bytes(buf).hex(' ').upper(),'CRC OK' if crc_ok(buf) else 'CRC mismatch / partial or merged frame'))
                buf.clear()
        while not stop.is_set():
            chunk=s.read(s.in_waiting or 1); now=time.monotonic()
            if chunk:
                if buf and now-last>=gap: flush()
                buf.extend(chunk); last=now
                if len(buf)>=4096: flush()
            elif buf and now-last>=gap: flush()
            stop.wait(min(gap/2,0.001))
        flush()

# Write functions use decimal FC numbers (15 = 0x0F, 16 = 0x10).
WRITE_FUNCTIONS={5:'write_coil',6:'write_register',15:'write_coils',16:'write_registers'}

def encode(value,kind,byte_order='Big',word_order='Big'):
    import math
    fmt,n=FORMATS[kind]
    if fmt in ('f','d'):
        v=float(value)
        if not math.isfinite(v): raise ValueError('Enter a finite float')
    else:
        s=str(value).strip(); v=int(s,16) if s.lower().lstrip('+-').startswith('0x') else int(s,10)
    data=struct.pack('>'+fmt,v)
    chunks=[data[i:i+2] for i in range(0,len(data),2)]
    if byte_order=='Little': chunks=[b[::-1] for b in chunks]
    if word_order=='Little': chunks.reverse()
    return [int.from_bytes(b,'big') for b in chunks]

def parse_write(fc,text,kind='UINT16',byte='Big',word='Big'):
    tokens=[s.strip() for s in text.split(',')]
    if not tokens or any(not t for t in tokens): raise ValueError('Enter comma-separated values without empty entries')
    if fc in (5,15):
        mapping={'0':False,'1':True,'off':False,'on':True,'false':False,'true':True}
        try: values=[mapping[t.lower()] for t in tokens]
        except KeyError: raise ValueError('Coils accept 0/1, ON/OFF or true/false') from None
    elif fc in (6,16):
        values=[w for t in tokens for w in encode(t,kind,byte,word)]
    else: raise ValueError('Unsupported write function')
    validate_write(fc,1,0,values)
    return values

def validate_write(fc,unit,address,values):
    if fc not in WRITE_FUNCTIONS or not 1<=unit<=247: raise ValueError('Invalid write function or unit (1–247)')
    limit={5:1,6:1,15:1968,16:123}[fc]
    if not 1<=len(values)<=limit: raise ValueError(f'FC{fc:02} accepts 1–{limit} raw values; use FC16 for multi-word data')
    validate_range(address,address+len(values)-1)
    if fc in (5,15):
        if any(type(v) is not bool for v in values): raise ValueError('Coils must be boolean')
    elif any(type(v) is not int or not 0<=v<=65535 for v in values): raise ValueError('Registers must be 0–65535')

def valid_write_ack(response,fc,unit,address,values):
    """Validate the actual PyModbus 3.11.3 response fields."""
    if (getattr(response,'function_code',None)!=fc or
        getattr(response,'dev_id',None)!=unit or
        getattr(response,'address',None)!=address):
        return False
    if fc==5: return getattr(response,'bits',None)==values
    if fc==6: return getattr(response,'registers',None)==values
    return getattr(response,'count',None)==len(values)

def write_operation(cfg,args,emit,stop,factory=make_client):
    fc,unit,address,values=(args[k] for k in ('fc','unit','address','values'))
    validate_write(fc,unit,address,values)
    if stop.is_set(): return
    raw=' '.join(f'{int(v):04X}' for v in values)
    target=cfg.get('port','') if cfg['mode']=='RTU' else f"{cfg.get('host','')}:{cfg.get('tcp_port','')}"
    def record(status,detail,actual=''):
        emit('write',(stamp(),target,unit,fc,address,raw,status,actual,detail));emit('status',status+': '+detail)
    c=factory(cfg,emit)
    try:
        if not c.connect(): record('Not sent','Cannot open connection');return
        if stop.is_set(): record('Not sent','Cancelled');return
        try:
            r=getattr(c,WRITE_FUNCTIONS[fc])(address,values[0] if fc in (5,6) else list(values),device_id=unit)
            if r is None or r.isError():
                code=getattr(r,'exception_code',None)
                record('Device exception' if code is not None else 'Unconfirmed',f'Modbus exception {code}; verify device state' if code is not None else 'No valid acknowledgement; write may have taken effect. Read before retrying.');return
        except Exception as exc:
            record('Unconfirmed',f'{exc}; write may have taken effect. Read before retrying.');return
        if not valid_write_ack(r,fc,unit,address,values):
            record('Unconfirmed','Response does not match requested unit, function, address or value/count. Read device state before retrying.');return
        if not args.get('verify',True) or stop.is_set():
            record('Acknowledged','Read-back disabled or cancelled');return
        try:
            status,actual,detail=read(c,1 if fc in (5,15) else 3,unit,address,len(values))
            actual_hex=' '.join(f'{int(v):04X}' for v in actual)
            if status!='OK':record('Acknowledged / not verified',detail or status,actual_hex)
            elif actual==values:record('Verified','Read-back matches requested raw values',actual_hex)
            else:record('Read-back differs','Device returned a different value',actual_hex)
        except Exception as exc:record('Acknowledged / not verified',str(exc))
    finally: c.close()
