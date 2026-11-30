# src/idf_component.yml next to this file pulls ESP-IDF components (espressif/w5500) for the ESP32 builds.
# Every file under src/ is part of the app (as PlatformIO generates it).
FILE(GLOB_RECURSE app_sources ${CMAKE_SOURCE_DIR}/src/*.*)
idf_component_register(SRCS ${app_sources})
