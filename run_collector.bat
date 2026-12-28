@echo off
cd /d "%~dp0"
echo ==== %date% %time% >> collector_log.csv
python collector.py >> collector_log.csv 2>&1
python paper.py >> collector_log.csv 2>&1