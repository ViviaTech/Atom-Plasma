cmake_minimum_required(VERSION 3.22)
project(atom-settings VERSION 0.1 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

find_package(Qt6 6.8 REQUIRED COMPONENTS
    Core
    Gui
    Quick
    QuickControls2
    Widgets
    DBus
    Concurrent
)

find_package(KF6KCMUtils REQUIRED)
find_package(KF6CoreAddons REQUIRED)
find_package(KF6Config REQUIRED)
find_package(KF6ColorScheme REQUIRED)
find_package(KF6I18n REQUIRED)
find_package(KF6WindowSystem REQUIRED)

add_executable(atom-settings
    src/main.cpp
    src/urlinterceptor.h
    src/urlinterceptor.cpp
    src/skintheme.h
    src/skintheme.cpp
    src/valuereaders.h
    src/valuereaders.cpp
    src/settingshost.h
    src/settingshost.cpp
    src/displaybackend.h
    src/displaybackend.cpp
    src/atombackend.h
    src/atombackend.cpp
)

target_include_directories(atom-settings PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)

target_link_libraries(atom-settings PRIVATE
    Qt6::Core
    Qt6::Gui
    Qt6::Quick
    Qt6::QuickControls2
    Qt6::Widgets
    Qt6::DBus
    Qt6::Concurrent
    KF6::KCMUtilsQuick
    KF6::KCMUtilsCore
    KF6::CoreAddons
    KF6::ConfigCore
    KF6::ColorScheme
    KF6::I18n
    KF6::WindowSystem
)
