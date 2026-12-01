#include <chrono>
#include <cstdio>
#include <random>
#include <string>
#include <thread>
#include <utility>
#include <variant>

#include "zenoh.hxx"

namespace {

constexpr auto ROUND_TRIP_TIMEOUT = std::chrono::seconds(10);
constexpr auto PUT_INTERVAL = std::chrono::milliseconds(100);
constexpr int MAX_LISTEN_ATTEMPTS = 16;
constexpr int MIN_LISTEN_PORT = 20000;
constexpr int MAX_LISTEN_PORT = 32767;
constexpr std::size_t SUBSCRIBER_QUEUE_CAPACITY = 16;
constexpr const char* KEY_EXPRESSION = "test_package/round_trip";
constexpr const char* PAYLOAD = "hello from zenoh-cpp";

std::string endpoint_list(const std::string& endpoint) {
    if (endpoint.empty()) {
        return "[]";
    }
    return "[\"" + endpoint + "\"]";
}

// Disables scouting so the two sessions only see each other, even when other tests run on the same host.
zenoh::Config make_isolated_config(const std::string& listen_endpoint, const std::string& connect_endpoint) {
    auto config = zenoh::Config::create_default();
    config.insert_json5("scouting/multicast/enabled", "false");
    config.insert_json5("scouting/gossip/enabled", "false");
    config.insert_json5("listen/endpoints", endpoint_list(listen_endpoint));
    config.insert_json5("listen/exit_on_failure", "true");
    config.insert_json5("connect/endpoints", endpoint_list(connect_endpoint));
    config.insert_json5("connect/timeout_ms", "5000");
    config.insert_json5("connect/exit_on_failure", "true");
    return config;
}

// Retries with another random port when the port is taken, instead of probing for a free one first.
std::pair<zenoh::Session, std::string> open_listening_session() {
    std::random_device random_device;
    std::uniform_int_distribution<int> port_distribution(MIN_LISTEN_PORT, MAX_LISTEN_PORT);
    for (int attempt = 1;; ++attempt) {
        const std::string locator = "tcp/127.0.0.1:" + std::to_string(port_distribution(random_device));
        try {
            return {zenoh::Session::open(make_isolated_config(locator, "")), locator};
        } catch (const zenoh::ZException&) {
            if (attempt == MAX_LISTEN_ATTEMPTS) {
                throw;
            }
        }
    }
}

}  // namespace

int main() {
    auto [publisher_session, locator] = open_listening_session();
    auto subscriber_session = zenoh::Session::open(make_isolated_config("", locator));

    const zenoh::KeyExpr key_expression(KEY_EXPRESSION);
    const auto subscriber =
        subscriber_session.declare_subscriber(key_expression, zenoh::channels::FifoChannel(SUBSCRIBER_QUEUE_CAPACITY));
    const auto publisher = publisher_session.declare_publisher(key_expression);

    // Samples put before the subscription reaches the publisher are lost, so keep putting until one arrives.
    const auto deadline = std::chrono::steady_clock::now() + ROUND_TRIP_TIMEOUT;
    while (std::chrono::steady_clock::now() < deadline) {
        publisher.put(zenoh::Bytes(PAYLOAD));
        std::this_thread::sleep_for(PUT_INTERVAL);
        const auto received = subscriber.handler().try_recv();
        if (!std::holds_alternative<zenoh::Sample>(received)) {
            continue;
        }
        const std::string payload = std::get<zenoh::Sample>(received).get_payload().as_string();
        if (payload != PAYLOAD) {
            std::fprintf(stderr, "Received unexpected payload '%s'\n", payload.c_str());
            return 1;
        }
        std::printf("Pub/sub round trip over %s succeeded: '%s'\n", locator.c_str(), payload.c_str());
        return 0;
    }
    std::fprintf(stderr, "No sample received within %lld seconds\n",
                 static_cast<long long>(ROUND_TRIP_TIMEOUT.count()));
    return 1;
}
