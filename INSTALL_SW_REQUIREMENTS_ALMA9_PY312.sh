#!/bin/sh
# Software requirements for AlmaLinux 9 with Python 3.12 as the users' "python3" and
# ROOT built from source with PyROOT for Python 3.12 (as on pc-mtd-mib01).
# ROOT and gcc-toolset are expected to be already installed and set up for the users.
# Run as root: sudo sh INSTALL_SW_REQUIREMENTS_ALMA9_PY312.sh
set -e

dnf -y install epel-release dnf-plugins-core
dnf config-manager --set-enabled crb

dnf -y install make \
cmake \
boost-devel \
iniparser-devel \
python3.12 \
python3.12-devel \
python3.12-pip \
python3.12-numpy \
python3.12-pybind11-devel \
xterm

# Not packaged for Python 3.12 on EL9
python3.12 -m pip install bitarray pandas pyserial

# python3-gobject (gi) exists only for Python 3.9 on EL9: the GUI (start_gui) is not available.
