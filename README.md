# TOFHIR2 DAQ and test-beam reconstruction

This repository contains the TOFHIR2 DAQ software and offline converters. This
guide covers the external-trigger event reconstruction used for the September
2025 CMS BTL test beam. It builds the converter, prepares the run-specific
inputs, and shows how to check the resulting ROOT files.

## Build the converter

### Dependencies

The validated setup was x86-64 AlmaLinux on `tb01`, with CMake 3.26, GCC 7.5,
Boost 1.72, Python 2.7.15 development libraries, iniparser, and ROOT 6.24/08.
The spill launcher uses the Python 3 standard library. The legacy CMake
configuration also requires the Python 2 headers and the matching
Boost.Python library. Building the offline converter uses no DAQ hardware.

1. Check out the `tofhir2b` branch containing this guide.

   ```bash
   git clone --branch tofhir2b https://github.com/De-Cristo/sw_daq_tofhir2.git
   cd sw_daq_tofhir2
   ```

2. Activate the existing lab environment, or create it from the captured
   Linux Conda package versions. ROOT and iniparser are installed separately.

   ```bash
   conda env create --file env-tofhir2.yml
   conda activate tofhir2
   python --version
   python3 --version
   ```

   On a DAQ host with the environment already installed, activate it with the
   host's Conda or Mamba setup. Use a separate build directory when changing
   compilers or library prefixes.

3. Select a ROOT installation compatible with your compiler and operating
   system. Use its `root-config` and shared libraries from the same prefix.
   The release page provides the source archive and platform-specific binaries.
   [ROOT 6.24/08 release](https://root.cern/releases/release-62408/)

   If you need to build ROOT from source, install ROOT's platform dependencies
   and configure a separate build directory. For example, from outside the
   TOFHIR checkout, the default ROOT build can be installed under your home
   directory with the following commands. [ROOT build guide](https://root.cern/getroot/build_from_source/)

   ```bash
   git clone --branch v6-24-08 --depth 1 https://github.com/root-project/root.git root-src
   cmake -S root-src -B root-build \
     -DCMAKE_BUILD_TYPE=Release \
     -DCMAKE_INSTALL_PREFIX="$HOME/opt/root-6.24.08"
   cmake --build root-build --target install --parallel 2
   ```

   PyROOT is optional for the converter. The PyROOT check below uses a ROOT
   build compatible with the Python interpreter running the check.

4. Install the iniparser development headers and library. The lab build uses
   `iniparser/iniparser.h` under `/usr/include` and needs `libiniparser.so` on
   the linker's library search path. The RPM development package used by the
   existing CentOS setup is `iniparser-devel`. Set the library directory to
   the actual location on your host, commonly `/usr/lib64` for a system install.

### Configure and compile

From the TOFHIR checkout with the environment active, set the two local
prefixes. The example uses the ROOT source installation above and a system
iniparser library. On `tb01`, point these variables at the installed lab
ROOT prefix and the Conda directory containing `libiniparser.so`.

```bash
export TOFHIR_ROOT_PREFIX="$HOME/opt/root-6.24.08"
export TOFHIR_INIPARSER_LIBDIR=/usr/lib64
export PATH="$TOFHIR_ROOT_PREFIX/bin:$PATH"
export LD_LIBRARY_PATH="$TOFHIR_ROOT_PREFIX/lib:$CONDA_PREFIX/lib:$TOFHIR_INIPARSER_LIBDIR${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

root-config --version
test -r "$TOFHIR_INIPARSER_LIBDIR/libiniparser.so"
test -r "$CONDA_PREFIX/lib/libboost_python27.so"

cmake -S . -B build \
  -DCMAKE_PREFIX_PATH="$CONDA_PREFIX;$TOFHIR_ROOT_PREFIX" \
  -DBOOST_ROOT="$CONDA_PREFIX" \
  -DBoost_NO_SYSTEM_PATHS=ON \
  -DBoost_NO_BOOST_CMAKE=ON \
  -DBoost_INCLUDE_DIR="$CONDA_PREFIX/include" \
  -DBoost_LIBRARY_DIR="$CONDA_PREFIX/lib" \
  -DBoost_PYTHON_LIBRARY="$CONDA_PREFIX/lib/libboost_python27.so" \
  -DCMAKE_C_FLAGS="-I/usr/include" \
  -DCMAKE_CXX_FLAGS="-I/usr/include" \
  -DPYTHON_EXECUTABLE="$CONDA_PREFIX/bin/python" \
  -DPYTHON_INCLUDE_DIR="$CONDA_PREFIX/include/python2.7" \
  -DPYTHON_LIBRARY="$CONDA_PREFIX/lib/libpython2.7.so" \
  -DCMAKE_C_COMPILER="$CONDA_PREFIX/bin/x86_64-conda-linux-gnu-gcc" \
  -DCMAKE_CXX_COMPILER="$CONDA_PREFIX/bin/x86_64-conda-linux-gnu-g++" \
  -DCMAKE_EXE_LINKER_FLAGS="-L$TOFHIR_INIPARSER_LIBDIR"

cmake --build build --target convert_raw_to_event_triggerExt --parallel 2
./build/convert_raw_to_event_triggerExt --help
./build/convert_TB_opt.py --help
```

CMake copies the launcher to the build directory and builds
`convert_raw_to_event_triggerExt` from the same event conversion source as
`convert_raw_to_event`. The existing acquisition programs and legacy
conversion entry points are also available through their original targets.

## Prepare one run

A raw base directory contains a subdirectory per run. For example, run 4392
has input files arranged as follows.

```text
raw/
  4392/
    config.ini
    tofhir.ini
    1.rawf
    1.idxf
    1.modf
    2.rawf
    2.idxf
    2.modf
    ...
```

- Each `.rawf` needs its matching `.idxf` step index. The converter also
  reads the corresponding `.modf` when the raw header declares a
  per-channel acquisition-mode table.
- Use the saved run `config.ini` for the software grouping and calibration
  settings. Preserve that file even when its settings differ from the
  archived family template.
- The launcher reads `attGain` from the run's `[TOFHIR]` section of
  `tofhir.ini`. The `config` entry in that section usually identifies the
  DAQ configuration family and preset. For run 4392 it points to
  `config_93.00/config_ith1_ithefilter.ini`.
- The converter needs the TDC and QDC calibration tables, channel map, and
  trigger map named by `config.ini`. If the INI specifies an energy
  calibration table, provide it as well. A QDC filename containing a format
  such as `%d` is resolved using the attenuator gain.
- `%CDIR%` means the directory containing the INI. When a referenced table
  is absent there, use `--calibration-dir` to supply the archive directory
  holding it. The launcher stages the INI and its tables together in the
  output workspace for the conversion.
- For runs with incomplete metadata, give the verified INI with `--config`
  and the recorded attenuator gain with `--att-gain`. Preserve the source of
  those settings with the run's reconstruction record.

## Reconstruct a spill or a run

The example below reads the local raw data on a DAQ host and uses the EOS
calibration archive. Adjust the raw and calibration paths to their locations
on your host. Use a new output directory on a local filesystem that supports
hard links, such as `/data2` on `tb01`. The launcher publishes a spill after
the converter succeeds and detects an existing output file before writing.

```bash
tb_raw_base=/data2/TOFHIR2/TB/raw
tb_archive=/eos/cms/store/group/dpg_mtd/comm_mtd/TB/MTDTB_H8_Sep2025/TOFHIR
tb_reco_base=$(mktemp -d /data2/TOFHIR2/TB/reco-check-XXXXXX)

./build/convert_TB_opt.py \
  --run 4392 --mode e_trgExt \
  --raw-base "$tb_raw_base" \
  --calibration-dir "$tb_archive/configs/config_93.00" \
  --output-base "$tb_reco_base" \
  --trigger-delay 0 \
  --spill 2

printf 'ROOT file at %s\n' "$tb_reco_base/4392/2_e.root"
```

Use the same command with a fresh output directory and omit `--spill` to
reconstruct all spills in numeric order. Repeat `--spill` to select several
stems, such as `--spill 2 --spill 3`. To resume after an error, select the
remaining spills and reuse the same configuration, gain, and delay.

The direct executable accepts a raw file prefix with no extension. Copy the
run INI and its referenced tables into one directory before invoking it.

```bash
tb_config_dir=$(mktemp -d "$tb_reco_base/config-4392-XXXXXX")
cp "$tb_raw_base/4392/config.ini" "$tb_config_dir/config.ini"
cp "$tb_archive/configs/config_93.00"/{tdc_calibration.tsv,qdc_calibration3.tsv,map_channel.tsv,map_trigger.tsv} \
  "$tb_config_dir/"
tb_staged_config="$tb_config_dir/config.ini"

./build/convert_raw_to_event_triggerExt \
  --config "$tb_staged_config" \
  -i "$tb_raw_base/4392/2" \
  --writeRoot --att 0 --trigger_delay 0 \
  -o "$tb_reco_base/4392-spill2-direct.root"
```

The trigger delay is an integer number of nanoseconds. The converter
subtracts `1000 × delay` from the saved `time` values, in picoseconds, for
TOFHIR channel 192. Event grouping uses the original hit times. Use the
delay recorded for the acquisition and calibration you are reproducing.
The run 4392 check used zero.

## Inspect and verify the ROOT output

The output has two trees.

| Tree | Contents |
| --- | --- |
| `data` | Grouped events with per-hit channel IDs, calibrated times, energy, raw TDC and QDC fields, and TAC IDs. |
| `index` | Scan settings and the event-entry intervals for each step in the input spill. |

Use a compatible PyROOT interpreter to check that the trees are readable
and contain the expected branches and entries.

```bash
export PYTHONPATH="$(root-config --libdir)${PYTHONPATH:+:$PYTHONPATH}"
python - "$tb_reco_base/4392/2_e.root" <<'PY'
import sys
import ROOT

f = ROOT.TFile.Open(sys.argv[1], "READ")
assert f and not f.IsZombie() and not f.TestBit(ROOT.TFile.kRecovered)
data, index = f.Get("data"), f.Get("index")
assert data and index
for name in ("channelID", "time", "energy", "t1fine", "tacID"):
    assert data.GetBranch(name), name
assert data.GetEntries() > 0 and index.GetEntries() > 0
print("Events: %d, index entries: %d" % (data.GetEntries(), index.GetEntries()))
print("Events with channel 192: %d" % data.GetEntries("Sum$(channelID==192)>0"))
PY
```

Check run provenance before comparing to a reference. Record the Git commit,
raw run and spill IDs, the INI and calibration table hashes, attenuator gain,
and trigger delay. Compare the event and index trees with the archived
output. For run 4392, spill 2, the zero-delay check on `tb01` covered
170,746 event entries and the index tree. The only archived difference was
the first `timeLast` value. The converter initializes it to zero before
the first event because there is no previous event timestamp. A separate
check with 88 ns confirmed the signed shift on channel 192 and equality
of the other branches.

The ROOT files contain TOFHIR event data. MCP waveform reconstruction and
synchronization use the scope or digitizer records separately. Check the
recorded trigger channel and available reference stream before matching.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `root-config` is missing or CMake reports a ROOT library error | Check that `PATH` and the runtime library search path point to the same ROOT installation. |
| CMake cannot find Boost.Python or Python libraries | Confirm that the Python 2 headers, library, and Boost.Python ABI all come from the activated environment. Use a fresh build directory after changing the environment. |
| Linker cannot find `-liniparser` | Set `TOFHIR_INIPARSER_LIBDIR` to the directory with the development library and reconfigure CMake. |
| A table is reported missing | Read the run INI and check the configuration family named in `tofhir.ini`. Supply the correct archive directory with `--calibration-dir`. Check the gain when the QDC filename includes a format specifier. |
| An input sidecar is missing | Locate the matching `.idxf` and any required `.modf` for the same spill prefix. |
| A ROOT output file already exists | Use a new output base for a fresh reconstruction, or select only the spills that are still missing. |
| Timing differs from a reference | Compare the raw spill, selected INI, calibration tables, gain, and trigger delay used by each conversion. |
