# Simora build base: ESP-IDF project file (see platformio.ini).
cmake_minimum_required(VERSION 3.16.0)
set(PROJECT_VER "0.1.0")   # without it ESP-IDF runs git describe
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(simora-app)
