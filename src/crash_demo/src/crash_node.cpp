// Node with a planted bug: on tick 5 it reads a sensor that was never
// registered. operator[] inserts a nullptr, and the dereference segfaults.

#include <chrono>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "rclcpp/rclcpp.hpp"

using namespace std::chrono_literals;

struct Sensor {
  std::string name;
  double value{0.0};
  double read() { return value += 0.1; }
};

class CrashNode : public rclcpp::Node {
public:
  CrashNode() : Node("crash_node") {
    for (const auto &name : {"gps", "baro"}) {
      owned_.push_back(std::make_unique<Sensor>(Sensor{name}));
      sensors_[name] = owned_.back().get();
    }
    timer_ = create_wall_timer(200ms, [this]() { tick(); });
  }

private:
  void tick() {
    ++count_;
    const std::string name = (count_ < 5) ? "gps" : "imu";
    RCLCPP_INFO(get_logger(), "tick %d: %s = %.2f", count_, name.c_str(),
                sample(name));
  }

  double sample(const std::string &name) {
    Sensor *s = sensors_[name]; // BUG: inserts nullptr for an unknown name
    return s->read();
  }

  std::vector<std::unique_ptr<Sensor>> owned_;
  std::unordered_map<std::string, Sensor *> sensors_;
  rclcpp::TimerBase::SharedPtr timer_;
  int count_{0};
};

int main(int argc, char **argv) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<CrashNode>());
  rclcpp::shutdown();
  return 0;
}
