cmake_minimum_required(VERSION 3.8)
project(crash_demo)

find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)

add_executable(crash_node src/crash_node.cpp)
target_compile_features(crash_node PUBLIC cxx_std_17)
ament_target_dependencies(crash_node rclcpp)

install(TARGETS crash_node DESTINATION lib/${PROJECT_NAME})

ament_package()
