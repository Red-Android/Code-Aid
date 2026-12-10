cmake_minimum_required(VERSION 3.21)
project(codeaid LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTORCC ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(Qt6 REQUIRED COMPONENTS Core Gui Network Qml Quick QuickControls2 DBus Test)

# Everything but main.cpp, shared by the app and the tests, so each source
# compiles once and a new file in src/ needs no line here.
file(GLOB codeaid_sources CONFIGURE_DEPENDS src/*.cpp src/*.h)
list(REMOVE_ITEM codeaid_sources ${CMAKE_SOURCE_DIR}/src/main.cpp)
add_library(codeaid_core STATIC ${codeaid_sources})
target_include_directories(codeaid_core PUBLIC src)
target_link_libraries(codeaid_core PUBLIC
  Qt6::Core Qt6::Gui Qt6::Network Qt6::Qml Qt6::Quick Qt6::QuickControls2 Qt6::DBus)
target_compile_options(codeaid_core PUBLIC -Wall -Wextra)

add_executable(codeaid src/main.cpp src/resources.qrc)
target_link_libraries(codeaid PRIVATE codeaid_core)

# The tests load the real Main.qml, so they carry the resources too.
enable_testing()
add_executable(codeaid_tests tests/codeaid_tests.cpp src/resources.qrc)
target_link_libraries(codeaid_tests PRIVATE codeaid_core Qt6::Test)
add_test(NAME codeaid_tests COMMAND codeaid_tests)
set_tests_properties(codeaid_tests PROPERTIES ENVIRONMENT QT_QPA_PLATFORM=offscreen)

find_package(Python3 COMPONENTS Interpreter)
if(Python3_Interpreter_FOUND)
  add_test(
    NAME python_tests
    COMMAND ${Python3_EXECUTABLE} -m unittest discover -s ${CMAKE_SOURCE_DIR}/tests -v
    WORKING_DIRECTORY ${CMAKE_SOURCE_DIR})
endif()

# `cmake --install build --prefix ~/.local` puts the app in the launcher
# before it is packaged; a package installs the same files under /usr.
include(GNUInstallDirs)
install(TARGETS codeaid RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
install(FILES share/codeaid.desktop DESTINATION ${CMAKE_INSTALL_DATADIR}/applications)
install(FILES share/codeaid.svg DESTINATION ${CMAKE_INSTALL_DATADIR}/icons/hicolor/scalable/apps)
install(FILES LICENSE DESTINATION ${CMAKE_INSTALL_DATADIR}/licenses/codeaid)
