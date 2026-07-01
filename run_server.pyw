import sys
import os

# Добавляем корневую директорию проекта в sys.path для корректных относительных импортов
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import server.main

if __name__ == "__main__":
    server.main.main()
