# Modbus Studio Professional 1.3.1

## Workspaces and appearance
- **Scanner & Analysis**: Device scanner, Register explorer, Bus analyzer.
- **Read & Write**: Live monitor / logger (read once or poll), Write editor.
- **Help** is separate. Connection settings and STOP remain shared; only one operation can run at a time.
- The **Appearance** menu in the top menu bar offers Light mode, Dark mode, Highlight color (eight presets or Custom color), and Reset appearance. Theme and accent are saved independently via QSettings. Color selection updates tab highlights, menu/table selections, focus outlines, progress, and chart; foreground shades are adjusted for readability. No extra dependencies.
- Double-click a device to open Register explorer; double-click a register to switch to Read & Write / Live monitor.

Read/write Python desktop toolkit for authorized Modbus diagnostics. English interface. Source and automated Windows executable builds.

## Windows (64-bit Python 3.12 recommended)
Extract the ZIP, open PowerShell in its folder, and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Alternatively double-click `install.bat`, then `start.bat`. No activation required. For an EXE, double-click `build_exe.bat` or use the following after installation:

```powershell
.\.venv\Scripts\python.exe -m pip install "pyinstaller>=6.11,<7"
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name ModbusStudio --collect-submodules pymodbus main.py
```

Expected output: `dist\ModbusStudioPro.exe`. Build on the target OS. Refer to GitHub Actions for the latest build result.

## Linux
Use Python 3.11 or 3.12, a desktop environment, Qt system libraries, and serial port permissions (often dialout group; log out and back in after changes).

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

## Features
- RTU over serial (8 data bits), TCP to one configured host/port, unit IDs 1–247.
- Active unit scans, selectable baud/parity/stop-bit candidates; valid exception responses indicate a responding unit. No guaranteed discovery of devices that ignore the selected probe.
- Register/coil explorer: FC01, FC02, FC03, FC04; single-address probes.
- Live monitor: one decoded value, polling 0.1–3600 s (actual period can be slower), signed/unsigned 16/32/64-bit integers, 32/64-bit floats, byte/word order, scale and offset.
- Live trend, rolling 2000 valid points; persistent CSV option during monitoring. All tables retain newest 5000 rows; manual exports contain displayed rows. Excel and CSV supported. Connection profiles as JSON.
- TX/RX byte trace from active PyModbus client; passive RTU byte capture with CRC checking of gap-delimited chunks. Not a complete protocol decoder or hardware-grade sniffer: USB buffering may merge/split frames, CRC mismatch can reflect capture boundaries. No passive TCP capture.
- Background worker, stop after current blocking request, only one operation at a time.

## Safe first test
Use an isolated test device or an authorized test network. Do not send active requests on an RTU bus where another master is operating. Use an electrically appropriate, physically receive-only RS485 adapter for passive capture; never assume ordinary adapters are safe to attach to a live bus. Write editor supports FC05, FC06, FC15 and FC16 (decimal). Confirm the target and raw values before sending; optional read-back is enabled by default. A missing acknowledgement does not mean the write failed: read before retrying. Check device-specific addresses and serial settings in its manual. The application uses zero-based addresses: conventional FC03 40001 = protocol address 0. Device addresses may be listed differently by the manufacturer. For an EM540 test, choose its actual configured serial settings, unit ID and documented register; 38400 is an example, not a claim about its factory settings.

## Tests and limitations
`python -m unittest -v test_engine test_write test_appearance` exercises pure decoding, CRC, read response handling, scan, cancellation, explorer and monitoring using fake clients. `TEST_RESULTS.txt` records the historical v1.3.0 test run; current test results are in GitHub Actions. The app uses the pinned PyModbus 3.11.3 API (`device_id`, `trace_packet`). The original local build environment could not install PySide6/PyModbus/pyserial. GitHub Actions now checks packaging, offline tests and packaged GUI startup; see the run for actual results. Physical RS485/TCP testing is not verified. This is a professional-feature prototype, not a certified industrial product. No network range discovery, multi-value logging, device-specific register database or guaranteed passive frame segmentation are included.

## Write editor
Select the correct connection, Unit ID and zero-based address. FC05 writes one coil; FC06 writes one 16-bit word; FC15 writes multiple coils; FC16 writes multiple registers. Enter comma-separated values, decimal or 0xHEX for integer types, decimal for float types, or ON/OFF/0/1 for coils. Use FC16 for 32/64-bit types; byte/word order applies to each typed value. Raw HEX preview shows what will be transmitted. Values are raw (no scaling). The write log retains displayed outcomes and can export CSV/XLSX. Read-back is optional because some writable registers are write-only or self-clearing; a matched read-back does not certify physical equipment behavior. Changing serial settings can prevent immediate verification. No automatic write retry or unit-zero broadcast.

## Automated builds and releases
[Windows builds](https://github.com/A3omrani/ModbusStudio/actions/workflows/windows.yml) · [Downloads](https://github.com/A3omrani/ModbusStudio/releases)

Every push or pull request to main runs offline unit tests and builds a Windows executable. Successful main builds publish a release for the version in `VERSION` if it does not already exist. Existing releases are never replaced automatically. Update VERSION and CHANGELOG.md together for each future release. SHA256SUMS.txt is included with releases. Builds are unsigned; tests do not establish live network or hardware compatibility.

## Reliability improvements (1.3.1)
Write acknowledgements are checked against the requested unit, function, address and value/count before reporting success. FC15 sends a copy of the coil list so library padding cannot mutate the values used for verification. Unscaled integer readings retain full integer precision in the table and value label; plotting remains floating-point. Packaged GUI startup and theme switching are included in the Windows workflow; real hardware is not tested by CI.

<!-- ui-design-concept -->
## UI design concept (illustration)

![AI-generated design concept, not an actual screenshot](docs/design-concepts/ui-concept.png)

This is an AI-generated design exploration with illustrative data and possible future features, not a screenshot or evidence of live testing. See the documentation above for current capabilities and limitations.
