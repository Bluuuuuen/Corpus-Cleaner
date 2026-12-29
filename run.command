#!/bin/sh
cd "$(dirname "$0")" || exit 1
PY=.venv/bin/python
if ! test -x $PY; then
  for p in python3.13 python3.12 python3.11 python3; do
    if command -v $p >/dev/null 2>&1 && $p -c 'import sys; sys.exit(not (3,11)<=sys.version_info[:2]<=(3,13))' 2>/dev/null; then
      $p -m venv .venv && break
    fi
  done
fi
if ! test -x $PY; then
  echo "未找到 Python 3.11 至 3.13，请先从 https://www.python.org/downloads/ 安装。"
  exit 1
fi
if ! $PY -m pip install -q --disable-pip-version-check -r requirements.txt; then
  echo "依赖安装失败，请检查网络后重新运行。"
  exit 1
fi
case "${1:-clean}" in
  ocr) "$PY" scripts/ocr_setup.py ;;
  clean) "$PY" scripts/clean.py ;;
  preflight|export) "$PY" scripts/tools.py "$@" ;;
  prepare|apply|check) "$PY" scripts/review.py "$@" ;;
  *) echo "clean | ocr | preflight | prepare | apply | check | export"; exit 1 ;;
esac
