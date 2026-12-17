#!/usr/bin/env python3
"""Reconstruct TOFHIR2 test-beam spills with the external-trigger event converter."""

import argparse
import configparser
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import tempfile


def read_ini(path):
    config = configparser.ConfigParser(
        interpolation=None, strict=False, inline_comment_prefixes=("#", ";")
    )
    with path.open(encoding="latin-1") as stream:
        config.read_file(stream)
    return config


def stage_config(config_path, calibration_dir, gain, work_dir):
    config = read_ini(config_path)
    keys = ["tdc_calibration_table", "qdc_calibration_table", "channel_map", "trigger_map"]
    if config.has_option("main", "energy_calibration_table"):
        keys.append("energy_calibration_table")

    staged_dir = work_dir / "calibration"
    staged_dir.mkdir()
    for key in keys:
        value = config.get("main", key).strip().strip("'\"")
        if key == "qdc_calibration_table":
            value = re.sub(r"%[-+0-9]*[diu]", lambda match: match[0] % gain, value)

        if value.upper().startswith("%CDIR%/"):
            relative = Path(value[len("%CDIR%/"):])
            if relative.is_absolute() or ".." in relative.parts or not relative.name:
                raise ValueError("Expected a table path below %CDIR% for " + key)
            source = config_path.parent / relative
            if not source.is_file() and calibration_dir is not None:
                source = calibration_dir / relative
            destination = staged_dir / relative
            if destination.is_file():
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
        else:
            original = re.sub(r"%PWD%", lambda _: str(Path.cwd()), value, flags=re.I)
            original = re.sub(r"%HOME%", lambda _: str(Path.home()), original, flags=re.I)
            source = Path(original)
            destination = None

        if not source.is_file() or source.stat().st_size == 0:
            raise ValueError("Missing or empty %s file: %s" % (key, source))
        if destination is not None:
            shutil.copy2(source, destination)
    return Path(shutil.copy2(config_path, staged_dir / config_path.name))


def check_spill(raw_file):
    with raw_file.open("rb") as stream:
        header = stream.read(64)
    if len(header) != 64:
        raise ValueError("Could not read a complete raw header from " + str(raw_file))
    mode_flag = struct.unpack_from("=Q", header, 24)[0]
    suffixes = (".idxf", ".modf") if mode_flag else (".idxf",)
    for suffix in suffixes:
        sidecar = raw_file.with_suffix(suffix)
        if not sidecar.is_file() or sidecar.stat().st_size == 0:
            raise ValueError("Missing or empty spill sidecar: " + str(sidecar))


def reconstruct(args):
    input_dir = args.raw_base.resolve() / str(args.run)
    output_dir = args.output_base.resolve() / str(args.run)
    converter = args.converter.resolve()
    if not converter.is_file() or not os.access(converter, os.X_OK):
        raise ValueError("Converter is missing or not executable: " + str(converter))

    config_path = (args.config or input_dir / "config.ini").resolve()
    gain = args.att_gain
    if gain is None:
        gain = read_ini(input_dir / "tofhir.ini").getint("TOFHIR", "attGain")
    if gain < 0:
        raise ValueError("attGain must be a non-negative integer")

    spills = {p.stem: p for p in input_dir.glob("*.rawf") if p.is_file()}
    requested = set(args.spill)
    missing = requested - spills.keys()
    if missing:
        raise ValueError("Spills absent from %s: %s" % (input_dir, ", ".join(sorted(missing))))
    selected = sorted(requested or spills, key=lambda stem: (
        not stem.isdecimal(), int(stem) if stem.isdecimal() else stem, stem
    ))
    if not selected:
        raise ValueError("No .rawf spills found in " + str(input_dir))

    outputs = {stem: output_dir / (stem + "_e.root") for stem in selected}
    for stem in selected:
        check_spill(spills[stem])
        output = outputs[stem]
        if output.exists() or output.is_symlink():
            raise ValueError("Output already exists: " + str(output))

    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".tofhir-reco-", dir=output_dir) as temp:
        work_dir = Path(temp)
        config = stage_config(config_path, args.calibration_dir, gain, work_dir)
        for stem in selected:
            output = outputs[stem]
            pending = work_dir / output.name
            command = [
                str(converter), "--config", str(config), "-i", str(spills[stem].with_suffix("")),
                "--writeRoot", "--att", str(gain), "--trigger_delay", str(args.trigger_delay),
                "-o", str(pending),
            ]
            print(" ".join(shlex.quote(arg) for arg in command), flush=True)
            subprocess.run(command, check=True)
            with pending.open("rb") as stream:
                if stream.read(4) != b"root":
                    raise ValueError("Converter output has no ROOT file header: " + str(pending))
            # Publishing via a hard link keeps partial files out of the output
            # directory and fails if another process has already written this spill.
            os.link(pending, output)
            pending.unlink()
            print("Wrote " + str(output), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-r", "--run", type=int, required=True, help="Run directory number")
    parser.add_argument("--mode", choices=["e_trgExt"], default="e_trgExt",
                        help="External-trigger event reconstruction")
    parser.add_argument("--raw-base", type=Path, required=True, help="Directory containing raw runs")
    parser.add_argument("--output-base", type=Path, required=True, help="Local directory for ROOT runs")
    parser.add_argument("--config", type=Path, help="Override the run's config.ini")
    parser.add_argument("--calibration-dir", type=Path,
                        help="Directory with tables missing beside config.ini")
    parser.add_argument("--att-gain", type=int, help="Override [TOFHIR] attGain in tofhir.ini")
    parser.add_argument("--trigger-delay", "--trigger_delay", type=int, default=0,
                        help="Integer nanoseconds to subtract from channel-192 ROOT times")
    parser.add_argument("--spill", action="append", default=[], metavar="STEM",
                        help="Reconstruct this .rawf stem only. Repeat to select several.")
    parser.add_argument("--converter", type=Path,
                        default=Path(__file__).with_name("convert_raw_to_event_triggerExt"),
                        help="Path to convert_raw_to_event_triggerExt (default: beside this script)")
    args = parser.parse_args()
    try:
        reconstruct(args)
    except (OSError, ValueError, configparser.Error, subprocess.CalledProcessError) as error:
        parser.exit(1, "error: %s\n" % error)


if __name__ == "__main__":
    main()
