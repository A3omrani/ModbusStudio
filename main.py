import sys, csv, json, math, queue, threading, time
from collections import deque
from pathlib import Path
from PySide6 import QtCore as C, QtWidgets as W, QtGui as G
import pyqtgraph as pg
from serial.tools import list_ports
import engine as E
from appearance import ACCENTS, DEFAULT_ACCENT, valid_color, accent_theme

class Window(W.QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('Modbus Studio Professional 1.3.1'); self.resize(1250,850)
        self.events=queue.Queue(maxsize=20000); self.stop_event=threading.Event(); self.worker=None; self.tables={}; self.profile_fields={}; self.samples=deque(maxlen=2000); self.t0=None; self.logfile=None; self.logwriter=None
        root=W.QWidget(); self.setCentralWidget(root); layout=W.QVBoxLayout(root)
        self.title_label=W.QLabel('MODBUS STUDIO  /  PROFESSIONAL'); self.title_label.setObjectName('brandTitle'); layout.addWidget(self.title_label)
        layout.addWidget(W.QLabel('Industrial diagnostics • Read / Write • Zero-based protocol addresses'))
        conn=W.QGroupBox('Connection settings'); layout.addWidget(conn); g=W.QGridLayout(conn)
        self.mode=self.combo(['RTU','TCP']); self.port=self.combo([],True); self.refresh_ports(); self.host=self.line('192.168.1.10'); self.tcp_port=self.spin(1,65535,502); self.baud=self.combo(['1200','2400','4800','9600','19200','38400','57600','115200'],True); self.baud.setCurrentText('19200'); self.parity=self.combo(['N','E','O']); self.stopbits=self.combo(['1','2']); self.timeout=self.dspin(.05,30,.4,2); self.delay=self.spin(0,10000,20)
        items=[('Transport',self.mode),('Serial port',self.port),('Baud',self.baud),('Parity',self.parity),('Stop bits',self.stopbits),('TCP host',self.host),('TCP port',self.tcp_port),('Timeout (s)',self.timeout),('Probe delay (ms)',self.delay)]
        for i,(name,widget) in enumerate(items): g.addWidget(W.QLabel(name),i//5*2,i%5);g.addWidget(widget,i//5*2+1,i%5); self.profile_fields[name]=widget
        self.refresh_button=self.button('Refresh COM ports',self.refresh_ports);g.addWidget(self.refresh_button,3,4)
        self.mode.currentTextChanged.connect(self.mode_changed); self.mode_changed()
        p=W.QHBoxLayout(); layout.addLayout(p); p.addWidget(self.button('Save profile',self.save_profile));p.addWidget(self.button('Load profile',self.load_profile));p.addStretch();self.stop_button=self.button('STOP operation',self.stop);self.stop_button.setEnabled(False);p.addWidget(self.stop_button)
        self.settings=C.QSettings('ModbusStudio','Professional')
        self.theme_name=self.settings.value('appearance/theme','Dark');self.theme_name=self.theme_name if self.theme_name in ('Dark','Light') else 'Dark'
        self.accent_color=self.settings.value('appearance/accent',DEFAULT_ACCENT);self.accent_color=self.accent_color.lower() if valid_color(self.accent_color) else DEFAULT_ACCENT
        self.make_appearance_menu()
        self.tabs=W.QTabWidget();self.tabs.setObjectName('workspaceTabs');layout.addWidget(self.tabs,1)
        self.pages={};self.groups={}
        for name in ('Scanner & Analysis','Read & Write'):
            tabs=W.QTabWidget();self.groups[name]=tabs;self.tabs.addTab(tabs,name)
        self.make_scan();self.make_registers();self.make_analyzer();self.make_monitor();self.make_writer();self.make_help()
        self.progress=W.QProgressBar();self.progress.setRange(0,1);self.progress.setValue(0);layout.addWidget(self.progress);self.status=W.QLabel('Ready');layout.addWidget(self.status)
        self.timer=C.QTimer(self);self.timer.timeout.connect(self.drain);self.timer.start(40)
        self.apply_theme()
    def make_appearance_menu(self):
        bar=self.menuBar();bar.setNativeMenuBar(False)
        menu=bar.addMenu('&Appearance')
        themes=G.QActionGroup(self);themes.setExclusive(True);self.theme_actions={}
        for name in ('Light','Dark'):
            action=menu.addAction(name+' mode');action.setCheckable(True);themes.addAction(action);self.theme_actions[name]=action
            action.triggered.connect(lambda checked,n=name:self.set_theme(n) if checked else None)
        menu.addSeparator();accent=menu.addMenu('Highlight color');colors=G.QActionGroup(self);colors.setExclusive(True);self.accent_actions={}
        for name,color in ACCENTS.items():
            pix=G.QPixmap(16,16);pix.fill(G.QColor(color));action=accent.addAction(G.QIcon(pix),name);action.setCheckable(True);colors.addAction(action);self.accent_actions[color]=action
            action.triggered.connect(lambda checked,c=color:self.set_accent(c) if checked else None)
        self.custom_action=accent.addAction('Custom color…');self.custom_action.setCheckable(True);colors.addAction(self.custom_action);self.custom_action.triggered.connect(self.pick_accent)
        self.theme_group=themes;self.color_group=colors
        menu.addSeparator();menu.addAction('Reset appearance',self.reset_appearance)
    def set_theme(self,name):
        self.theme_name=name;self.apply_theme()
    def set_accent(self,color):
        self.accent_color=color.lower();self.apply_theme()
    def pick_accent(self,*_):
        color=W.QColorDialog.getColor(G.QColor(self.accent_color),self,'Choose highlight color')
        if color.isValid():self.set_accent(color.name())
        else:self.sync_appearance_menu()
    def reset_appearance(self,*_):
        self.theme_name='Dark';self.accent_color=DEFAULT_ACCENT;self.apply_theme()
    def sync_appearance_menu(self):
        self.theme_actions[self.theme_name].setChecked(True)
        self.accent_actions.get(self.accent_color,self.custom_action).setChecked(True)
    def apply_theme(self):
        name=self.theme_name
        colors=accent_theme(THEMES[name],self.accent_color)
        self.sync_appearance_menu()
        app=W.QApplication.instance()
        palette=G.QPalette()
        role=G.QPalette.ColorRole
        for key, color in {'Window':'window','WindowText':'text','Base':'base','AlternateBase':'header','Text':'text','Button':'button','ButtonText':'text','Highlight':'selection','HighlightedText':'selected_text','ToolTipBase':'base','ToolTipText':'text','PlaceholderText':'muted','Link':'accent','BrightText':'selected_text'}.items():
            palette.setColor(getattr(role,key),G.QColor(colors[color]))
        for r in (role.WindowText,role.Text,role.ButtonText):
            palette.setColor(G.QPalette.ColorGroup.Disabled,r,G.QColor(colors['muted']))
        app.setPalette(palette)
        app.setStyleSheet(theme_stylesheet(colors))
        self.plot.setBackground(colors['base'])
        self.curve.setPen(pg.mkPen(colors['chart'],width=2))
        for side in ('left','bottom','right','top'):
            axis=self.plot.getAxis(side)
            axis.setPen(pg.mkPen(colors['muted']))
            axis.setTextPen(pg.mkPen(colors['text']))
            axis.label.setDefaultTextColor(G.QColor(colors['text']))
        self.settings.setValue('appearance/theme',name)
        self.settings.setValue('appearance/accent',self.accent_color)
        self.settings.sync()
    def combo(self,items,editable=False):
        w=W.QComboBox(); w.addItems(items);w.setEditable(editable);return w
    def line(self,text=''): return W.QLineEdit(text)
    def spin(self,lo,hi,val):
        w=W.QSpinBox();w.setRange(lo,hi);w.setValue(val);return w
    def dspin(self,lo,hi,val,dec=3):
        w=W.QDoubleSpinBox();w.setDecimals(dec);w.setRange(lo,hi);w.setValue(val);return w
    def button(self,text,fn):
        w=W.QPushButton(text);w.clicked.connect(fn);return w
    def fc(self): return self.combo(['01 - Coils','02 - Discrete inputs','03 - Holding registers','04 - Input registers'])
    def fcval(self,w): return int(w.currentText()[:2])
    def page(self,name,desc):
        w=W.QWidget();l=W.QVBoxLayout(w)
        group={'Device scanner':'Scanner & Analysis','Register explorer':'Scanner & Analysis','Bus analyzer':'Scanner & Analysis','Live monitor / logger':'Read & Write','Write editor':'Read & Write'}.get(name)
        parent=self.groups[group] if group else self.tabs
        parent.addTab(w,name);self.pages[name]=(parent,w)
        t=W.QLabel(desc);t.setWordWrap(True);l.addWidget(t);return l
    def select_page(self,name):
        parent,page=self.pages[name]
        if parent is not self.tabs:self.tabs.setCurrentWidget(parent)
        parent.setCurrentWidget(page)
    def controls(self,l,fields):
        g=W.QGridLayout();l.addLayout(g)
        for i,(label,w) in enumerate(fields):
            g.addWidget(W.QLabel(label),i//4*2,i%4);g.addWidget(w,i//4*2+1,i%4)
        return g
    def table(self,l,key,headers):
        t=W.QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers);t.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers);t.setSelectionBehavior(W.QAbstractItemView.SelectionBehavior.SelectRows);t.horizontalHeader().setSectionResizeMode(W.QHeaderView.ResizeMode.Interactive);t.horizontalHeader().setStretchLastSection(True);t.verticalHeader().hide();l.addWidget(t,1);self.tables[key]=t
        r=W.QHBoxLayout();l.addLayout(r);r.addWidget(self.button('Export CSV / XLSX',lambda:self.export(key)));r.addWidget(self.button('Clear display',lambda:self.clear_table(key)));r.addStretch();return t
    def make_scan(self):
        l=self.page('Device scanner','Active scans send read requests. Only use an authorized test bus with no other RTU master. A Modbus exception also confirms a responding device.')
        self.sfirst=self.spin(1,247,1);self.slast=self.spin(1,247,10);self.sfc=self.fc();self.sfc.setCurrentIndex(2);self.saddr=self.spin(0,65535,0);self.auto=W.QCheckBox('Try multiple serial settings');self.bauds=self.line('9600,19200,38400');self.parities=self.line('N,E,O');self.stops=self.line('1,2')
        self.controls(l,[('First unit',self.sfirst),('Last unit',self.slast),('Function',self.sfc),('Probe address',self.saddr),('Auto detection',self.auto),('Baud rates',self.bauds),('Parities',self.parities),('Stop bits',self.stops)])
        self.scan_button=self.button('Start device scan',self.start_scan);l.addWidget(self.scan_button)
        t=self.table(l,'device',['Unit ID','Baud','Parity','Stop bits','Status','Value / detail']);t.cellDoubleClicked.connect(self.use_device)
    def make_registers(self):
        l=self.page('Register explorer','Read one address per request to identify individual valid addresses. Address 0 corresponds to conventional 40001 for FC03 or 30001 for FC04.')
        self.runit=self.spin(1,247,1);self.rfc=self.fc();self.rfc.setCurrentIndex(2);self.rfirst=self.spin(0,65535,0);self.rlast=self.spin(0,65535,20)
        self.controls(l,[('Unit',self.runit),('Function',self.rfc),('First address',self.rfirst),('Last address',self.rlast)])
        self.reg_button=self.button('Scan registers',self.start_registers);l.addWidget(self.reg_button);t=self.table(l,'register',['Address','Status','Raw decimal','Hex','Detail']);t.cellDoubleClicked.connect(self.use_register)
    def make_monitor(self):
        l=self.page('Live monitor / logger','Read one decoded value, display a rolling trend and optionally log every sample directly to a CSV file. Scale is applied as raw × scale + offset.')
        self.munit=self.spin(1,247,1);self.mfc=self.fc();self.mfc.setCurrentIndex(2);self.maddr=self.spin(0,65535,0);self.kind=self.combo(list(E.FORMATS));self.byte=self.combo(['Big','Little']);self.word=self.combo(['Big','Little']);self.scale=self.dspin(-1e9,1e9,1,8);self.offset=self.dspin(-1e9,1e9,0,8);self.interval=self.dspin(.1,3600,1,2);self.disklog=W.QCheckBox('Log all samples to CSV')
        self.controls(l,[('Unit',self.munit),('Function',self.mfc),('Address',self.maddr),('Data type',self.kind),('Byte order',self.byte),('Word order',self.word),('Scale',self.scale),('Offset',self.offset),('Interval (s)',self.interval),('Persistent log',self.disklog)])
        r=W.QHBoxLayout();l.addLayout(r);self.once_button=self.button('Read once',lambda:self.start_monitor(True));self.mon_button=self.button('Start polling',lambda:self.start_monitor(False));r.addWidget(self.once_button);r.addWidget(self.mon_button);self.value_label=W.QLabel('—');self.value_label.setObjectName('liveValue');r.addWidget(self.value_label,1)
        self.plot=pg.PlotWidget();self.plot.showGrid(x=True,y=True,alpha=.25);self.plot.setLabel('bottom','Elapsed time','s');self.plot.setLabel('left','Value');self.curve=self.plot.plot();l.addWidget(self.plot,1);self.table(l,'sample',['Timestamp','Unit','FC','Address','Status','Value','Raw HEX','Detail'])
    def make_analyzer(self):
        l=self.page('Bus analyzer','TX/RX traces are captured during active operations. Passive RTU capture does not transmit; use a receive-only RS485 adapter. USB buffering can split or merge frames; CRC is best-effort for passive chunks.')
        self.sniff_button=self.button('Start passive serial capture',self.start_sniff);l.addWidget(self.sniff_button);self.table(l,'frame',['Timestamp','Direction','Transport','HEX bytes','CRC / note'])
    def make_writer(self):
        l=self.page('Write editor','Write coils or holding registers on an authorized device. Addresses are zero-based. Multiple values are comma-separated; multi-word types use FC16. Verify checks the raw values after writing.')
        self.wunit=self.spin(1,247,1);self.waddr=self.spin(0,65535,0)
        self.wfc=self.combo(['05 - Write single coil','06 - Write single register','15 - Write multiple coils','16 - Write multiple registers']);self.wfc.setCurrentIndex(1)
        self.wkind=self.combo(list(E.FORMATS));self.wbyte=self.combo(['Big','Little']);self.wword=self.combo(['Big','Little']);self.wvalue=self.line('0');self.wverify=W.QCheckBox('Read back after write');self.wverify.setChecked(True)
        self.controls(l,[('Unit',self.wunit),('Function (decimal)',self.wfc),('Start address',self.waddr),('Data type',self.wkind),('Byte order',self.wbyte),('Word order',self.wword),('Value(s), decimal / 0xHEX',self.wvalue),('Verification',self.wverify)])
        self.wpreview=W.QLabel('');self.wpreview.setWordWrap(True);l.addWidget(self.wpreview)
        self.write_button=self.button('WRITE to device…',self.start_write);l.addWidget(self.write_button)
        self.table(l,'write',['Timestamp','Target','Unit','FC','Address','Requested HEX','Status','Read-back HEX','Detail'])
        for w in (self.wfc,self.wkind,self.wbyte,self.wword):w.currentTextChanged.connect(self.update_write_preview)
        self.wvalue.textChanged.connect(self.update_write_preview);self.waddr.valueChanged.connect(self.update_write_preview);self.update_write_preview()
    def write_args(self):
        fc=self.fcval(self.wfc);values=E.parse_write(fc,self.wvalue.text(),self.wkind.currentText(),self.wbyte.currentText(),self.wword.currentText());unit=self.wunit.value();addr=self.waddr.value();E.validate_write(fc,unit,addr,values)
        return dict(fc=fc,unit=unit,address=addr,values=values,verify=self.wverify.isChecked())
    def update_write_preview(self,*_):
        coils=self.fcval(self.wfc) in (5,15)
        for w in (self.wkind,self.wbyte,self.wword):w.setEnabled(not coils)
        try:
            a=self.write_args();v=a['values'];raw=' '.join(f'{int(x):04X}' for x in v[:24]);self.wpreview.setText(f"Raw HEX: {raw}{' …' if len(v)>24 else ''} | {len(v)} values | Address {a['address']}–{a['address']+len(v)-1}")
        except Exception as e:self.wpreview.setText('Invalid input: '+str(e))
    def start_write(self):
        if self.worker is not None:return
        try:
            cfg=self.cfg();a=self.write_args();target=(f"{cfg['port']} / {cfg['baud']} / {cfg['parity']} / {cfg['stop']}" if cfg['mode']=='RTU' else f"{cfg['host']}:{cfg['tcp_port']}")
            raw=' '.join(f'{int(v):04X}' for v in a['values']);msg=f"Target: {target}\nUnit: {a['unit']} | FC: {a['fc']:02}\nAddress: {a['address']}–{a['address']+len(a['values'])-1}\nRaw HEX: {raw}\n\nThis changes the device. Confirm the register map and isolate any existing RTU master. Send one write request?"
            box=W.QMessageBox(self);box.setIcon(W.QMessageBox.Icon.Warning);box.setWindowTitle('Confirm Modbus write');box.setText('Send write request to device?');box.setInformativeText(msg if len(raw)<200 else msg.replace(raw,raw[:200]+' …'));box.setDetailedText(raw);box.setStandardButtons(W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No);box.setDefaultButton(W.QMessageBox.StandardButton.No)
            if box.exec()!=W.QMessageBox.StandardButton.Yes:return
            self.start(E.write_operation,cfg,a,'write',False)
        except Exception as e:self.fail(e)
    def make_help(self):
        l=self.page('Help','Modbus Studio Professional 1.3.1 • Read/write engineering toolkit'); t=W.QTextBrowser();t.setPlainText('WORKSPACES\nScanner & Analysis contains Device scanner, Register explorer and Bus analyzer. Read & Write contains Live monitor / logger and Write editor. Appearance in the menu bar controls Light/Dark and highlight color.\n\nSTART\nSelect RTU or TCP, configure the connection and use Device scanner. Double-click a responding unit to copy its settings to the connection and register/monitor tabs. Double-click a register to select it in the monitor.\n\nADDRESSES\nAll addresses are zero-based. FC03: 40001 → 0. FC04: 30001 → 0. Always check the device manual.\n\nSAFE OPERATION\nNever run an active RTU scan on a bus with an existing master. Write editor supports FC05/06/15/16; confirm target and raw values. Read-back is optional. Passive capture needs a physically receive-only adapter and does not guarantee frame timing.\n\nDATA\nByte order swaps bytes within each word; word order reverses the word sequence. FC01/02 are decoded as 0 or 1. CSV/XLSX exports contain the displayed rows only; persistent monitor CSV includes every handled sample. Tables retain the newest 5000 rows; graph retains the newest 2000 valid points.\n\nAUTO SCAN\nSettings are tested exhaustively for the selected probe and unit range; devices that do not respond to that probe can be missed. Scan duration depends on timeout and candidate count.');l.addWidget(t)
    def refresh_ports(self):
        old=self.port.currentText();self.port.clear();self.port.addItems([x.device for x in list_ports.comports()]);self.port.setCurrentText(old or (self.port.itemText(0) if self.port.count() else 'COM3'))
    def mode_changed(self,*_):
        rtu=self.mode.currentText()=='RTU'
        for w in (self.port,self.baud,self.parity,self.stopbits):w.setEnabled(rtu)
        for w in (self.host,self.tcp_port):w.setEnabled(not rtu)
    def cfg(self):
        rtu=self.mode.currentText()=='RTU'; baud=int(self.baud.currentText()) if rtu else 19200
        if rtu and (not self.port.currentText().strip() or baud<=0):raise ValueError('Enter serial port and valid baud rate')
        if not rtu and not self.host.text().strip():raise ValueError('Enter TCP host')
        return dict(mode=self.mode.currentText(),port=self.port.currentText().strip(),host=self.host.text().strip(),tcp_port=self.tcp_port.value(),baud=baud,parity=self.parity.currentText(),stop=int(self.stopbits.currentText()),timeout=self.timeout.value())
    def fail(self,e):W.QMessageBox.warning(self,'Modbus Studio',str(e))
    def confirm(self,cfg):
        return W.QMessageBox.question(self,'Confirm active operation','Use only an authorized device/network. For RTU, disconnect any existing master before proceeding. Continue?',W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No,W.QMessageBox.StandardButton.No)==W.QMessageBox.StandardButton.Yes
    def emit(self,key,val):
        # Bounded queue; block rather than silently lose logger samples.
        self.events.put((key,val))
    def start(self,fn,cfg,args,key,active=True):
        if self.worker is not None: return
        if active and not self.confirm(cfg):return
        if key=='sample' and self.disklog.isChecked():
            path,_=W.QFileDialog.getSaveFileName(self,'Save persistent CSV','monitor.csv','CSV (*.csv)')
            if not path:return
            if not path.lower().endswith('.csv'):path+='.csv'
            try:
                self.logfile=open(path,'w',encoding='utf-8-sig',newline='');self.logwriter=csv.writer(self.logfile);self.logwriter.writerow(['Timestamp','Unit','FC','Address','Status','Value','Raw HEX','Detail'])
            except OSError as e:self.fail(e);return
        if key!='write':self.clear_table(key)
        self.stop_event.clear();self.progress.setRange(0,0);self.status.setText('Running…');self.stop_button.setEnabled(True)
        for w in (self.scan_button,self.reg_button,self.once_button,self.mon_button,self.sniff_button,self.write_button):w.setEnabled(False)
        def run():
            try:fn(cfg,args,self.emit,self.stop_event)
            except Exception as e:self.emit('error',f'{type(e).__name__}: {e}')
            finally:self.emit('finished',None)
        self.worker=threading.Thread(target=run,daemon=True);self.worker.start()
    def start_scan(self):
        try:
            cfg=self.cfg();auto=self.auto.isChecked() and cfg['mode']=='RTU'; b=[int(x.strip()) for x in self.bauds.text().split(',')] if auto else [cfg['baud']];p=[x.strip().upper() for x in self.parities.text().split(',')] if auto else [cfg['parity']];s=[int(x.strip()) for x in self.stops.text().split(',')] if auto else [cfg['stop']]
            if not b or any(x<=0 or x>1000000 for x in b) or any(x not in ('N','E','O') for x in p) or any(x not in (1,2) for x in s):raise ValueError('Invalid automatic serial candidates')
            first,last=self.sfirst.value(),self.slast.value();E.validate_range(first,last,1,247);args=dict(first=first,last=last,fc=self.fcval(self.sfc),address=self.saddr.value(),auto=auto,bauds=list(dict.fromkeys(b)),parities=list(dict.fromkeys(p)),stops=list(dict.fromkeys(s)),delay=self.delay.value());self.start(E.scan,cfg,args,'device')
        except Exception as e:self.fail(e)
    def start_registers(self):
        try:
            first,last=self.rfirst.value(),self.rlast.value();E.validate_range(first,last);self.start(E.explore,self.cfg(),dict(first=first,last=last,fc=self.fcval(self.rfc),unit=self.runit.value(),delay=self.delay.value()),'register')
        except Exception as e:self.fail(e)
    def start_monitor(self,once):
        try:
            fc=self.fcval(self.mfc);kind=self.kind.currentText();addr=self.maddr.value();E.validate_range(addr,addr+(1 if fc<3 else E.FORMATS[kind][1])-1);self.start(E.monitor,self.cfg(),dict(fc=fc,kind=kind,unit=self.munit.value(),address=addr,byte=self.byte.currentText(),word=self.word.currentText(),scale=self.scale.value(),offset=self.offset.value(),interval=self.interval.value(),once=once),'sample')
        except Exception as e:self.fail(e)
    def start_sniff(self):
        try:
            cfg=self.cfg()
            if cfg['mode']!='RTU':raise ValueError('Select RTU for passive serial capture')
            self.start(E.sniff,cfg,{},'frame',False)
        except Exception as e:self.fail(e)
    def stop(self):self.stop_event.set();self.status.setText('Stopping after current request…');self.stop_button.setEnabled(False)
    def append(self,key,vals):
        t=self.tables[key];n=t.rowCount()
        if n>=5000:t.removeRow(0);n-=1
        t.insertRow(n)
        for i,v in enumerate(vals):t.setItem(n,i,W.QTableWidgetItem('' if v is None else str(v)))
        if n%20==0:t.scrollToBottom()
    def drain(self):
        redraw=False; error=None
        for _ in range(500):
            try:key,val=self.events.get_nowait()
            except queue.Empty:break
            if key in self.tables:
                self.append(key,val)
                if key=='sample':
                    if self.logwriter:
                        try:self.logwriter.writerow(val);self.logfile.flush()
                        except OSError as e:self.stop_event.set();error=f'Log write failed: {e}';self.logwriter=None
                    self.value_label.setText(str(val[5]) if isinstance(val[5],int) else f'{val[5]:.9g}' if val[5] is not None else val[4])
                    if val[5] is not None and math.isfinite(val[5]):
                        now=time.monotonic();self.t0=now if self.t0 is None else self.t0;self.samples.append((now-self.t0,val[5]));redraw=True
            elif key=='progress': self.progress.setRange(0,val[1]);self.progress.setValue(val[0]);self.status.setText(val[2])
            elif key=='status':self.status.setText(val)
            elif key=='error':error=val;self.status.setText(val)
            elif key=='finished':
                self.worker=None;self.stop_button.setEnabled(False)
                for w in (self.scan_button,self.reg_button,self.once_button,self.mon_button,self.sniff_button,self.write_button):w.setEnabled(True)
                if self.progress.maximum()==0:self.progress.setRange(0,1);self.progress.setValue(1)
                if self.logfile:self.logfile.close();self.logfile=None;self.logwriter=None
                if self.status.text().startswith(('Running','Stopping')):self.status.setText('Operation ended')
        if redraw and self.samples:
            x,y=zip(*self.samples);self.curve.setData(x,y)
        if error:self.fail(error)
    def clear_table(self,key):
        self.tables[key].setRowCount(0)
        if key=='sample':self.samples.clear();self.t0=None;self.curve.setData([],[]);self.value_label.setText('—')
    def use_device(self,row,col):
        t=self.tables['device'];u=int(t.item(row,0).text());self.runit.setValue(u);self.munit.setValue(u);self.wunit.setValue(u)
        if t.item(row,1).text():self.mode.setCurrentText('RTU');self.baud.setCurrentText(t.item(row,1).text());self.parity.setCurrentText(t.item(row,2).text());self.stopbits.setCurrentText(t.item(row,3).text())
        else:self.mode.setCurrentText('TCP')
        self.select_page('Register explorer')
    def use_register(self,row,col):
        self.maddr.setValue(int(self.tables['register'].item(row,0).text()));self.munit.setValue(self.runit.value());self.mfc.setCurrentIndex(self.rfc.currentIndex());self.select_page('Live monitor / logger')
    def export(self,key):
        t=self.tables[key];path,kind=W.QFileDialog.getSaveFileName(self,'Export displayed rows',key+'.csv','CSV (*.csv);;Excel (*.xlsx)')
        if not path:return
        if not path.lower().endswith(('.csv','.xlsx')):path+= '.xlsx' if 'Excel' in kind else '.csv'
        rows=[[t.horizontalHeaderItem(c).text() for c in range(t.columnCount())]]+[[t.item(r,c).text() if t.item(r,c) else '' for c in range(t.columnCount())] for r in range(t.rowCount())]
        # Neutralize spreadsheet formula injection in text cells (including CSV).
        rows=[["'"+v if v.startswith(('=','+','@','\t','\r')) or (v.startswith('-') and not v[1:].replace('.','',1).isdigit()) else v for v in row] for row in rows]
        try:
            if path.lower().endswith('.xlsx'):
                from openpyxl import Workbook
                wb=Workbook();ws=wb.active;ws.title=key;[ws.append(row) for row in rows];ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions;wb.save(path)
            else:
                with open(path,'w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(rows)
            self.status.setText(f'Exported {len(rows)-1} rows to {path}')
        except Exception as e:self.fail(e)
    def save_profile(self):
        path,_=W.QFileDialog.getSaveFileName(self,'Save connection profile','profile.json','JSON (*.json)')
        if path:
            try:
                if not path.lower().endswith('.json'):path+='.json'
                Path(path).write_text(json.dumps(self.cfg()|{'delay':self.delay.value()},indent=2),encoding='utf-8')
            except Exception as e:self.fail(e)
    def load_profile(self):
        path,_=W.QFileDialog.getOpenFileName(self,'Load connection profile','','JSON (*.json)')
        if path:
            try:
                d=json.loads(Path(path).read_text(encoding='utf-8'));self.mode.setCurrentText(d['mode']);self.port.setCurrentText(d['port']);self.host.setText(d['host']);self.tcp_port.setValue(d['tcp_port']);self.baud.setCurrentText(str(d['baud']));self.parity.setCurrentText(d['parity']);self.stopbits.setCurrentText(str(d['stop']));self.timeout.setValue(d['timeout']);self.delay.setValue(d.get('delay',20))
            except Exception as e:self.fail(e)
    def closeEvent(self,event):
        if self.worker is not None:self.stop();event.ignore();self.status.setText('Stopping; close again when operation ends.')
        else:event.accept()

THEMES={
    'Dark': dict(window='#18232c',text='#e3edf2',base='#101820',border='#3c5261',button='#244751',hover='#36636e',pressed='#39616a',disabled='#26333b',muted='#a3b0b9',header='#253944',selection='#285c68',selected_text='#ffffff',accent='#74d7ce',progress='#378d87'),
    'Light': dict(window='#f2f5f7',text='#152b38',base='#ffffff',border='#a8bac5',button='#dcecef',hover='#c6e2e5',pressed='#b0d7dc',disabled='#e4e9ec',muted='#586b77',header='#e2eaf0',selection='#156b76',selected_text='#ffffff',accent='#076c69',progress='#168579'),
}

def theme_stylesheet(c):
    return f"""
    QWidget {{ font-size:13px; }}
    QMainWindow, QDialog, QTabWidget::pane {{ background:{c['window']}; color:{c['text']}; }}
    QLabel#brandTitle {{ font-size:24px;font-weight:bold;color:{c['accent']}; }}
    QLabel#liveValue {{ font-size:24px;color:{c['accent']}; }}
    QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QTextBrowser,QTableWidget {{ background:{c['base']};color:{c['text']};border:1px solid {c['border']};border-radius:4px;padding:4px;selection-background-color:{c['selection']};selection-color:{c['selected_text']}; }}
    QComboBox QAbstractItemView {{ background:{c['base']};color:{c['text']};selection-background-color:{c['selection']};selection-color:{c['selected_text']}; }}
    QPushButton {{ background:{c['button']};color:{c['text']};border:1px solid {c['border']};border-radius:5px;padding:8px;font-weight:600; }}
    QPushButton:hover {{ background:{c['hover']}; }}
    QPushButton:pressed {{ background:{c['pressed']}; }}
    QPushButton:disabled {{ background:{c['disabled']};color:{c['muted']}; }}
    QGroupBox {{ border:1px solid {c['border']};border-radius:5px;margin-top:12px;padding-top:12px; }}
    QGroupBox::title {{ subcontrol-origin:margin;left:8px; }}
    QHeaderView::section {{ background:{c['header']};color:{c['text']};padding:6px;border:0; }}
    QTabBar::tab {{ background:{c['header']};color:{c['text']};padding:10px 15px; }}
    QTabBar::tab:selected {{ background:{c['selection']};color:{c['selected_text']}; }}
    QProgressBar {{ border:1px solid {c['border']};text-align:center; }}
    QProgressBar::chunk {{ background:{c['progress']}; }}
    QMenuBar, QMenu {{ background:{c['header']};color:{c['text']}; }}
    QMenuBar::item {{ padding:6px 12px; }}
    QMenu::item {{ padding:7px 26px 7px 24px; }}
    QMenuBar::item:selected, QMenu::item:selected {{ background:{c['selection']};color:{c['selected_text']}; }}
    QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus,QPushButton:focus {{ border:1px solid {c['focus']}; }}
    QTabWidget#workspaceTabs > QTabBar::tab {{ font-weight:bold;padding:11px 22px; }}
    QToolTip {{ background:{c['base']};color:{c['text']};border:1px solid {c['border']}; }}
    """

if __name__=='__main__':
    smoke='--smoke-test' in sys.argv
    app=W.QApplication([a for a in sys.argv if a!='--smoke-test']);app.setStyle('Fusion')
    if smoke:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            C.QSettings.setDefaultFormat(C.QSettings.Format.IniFormat)
            C.QSettings.setPath(C.QSettings.Format.IniFormat,C.QSettings.Scope.UserScope,folder)
            window=Window();window.show()
            window.set_theme('Light');window.set_accent('#2563eb')
            window.select_page('Write editor');window.set_theme('Dark')
            C.QTimer.singleShot(150,app.quit);sys.exit(app.exec())
    window=Window();window.show();sys.exit(app.exec())
