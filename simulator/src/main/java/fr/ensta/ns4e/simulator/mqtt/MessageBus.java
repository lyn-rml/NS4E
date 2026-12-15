package fr.ensta.ns4e.simulator.mqtt;

/**
 * What the simulator needs from MQTT: publish, and be told about incoming messages.
 *
 * <p>The engine depends on this small interface, not on Paho directly: the real
 * implementation is MqttGateway, and tests use an in-memory fake (no broker needed).
 */
public interface MessageBus {

    /** QoS 0: "at most once". Used for measurements: a lost one is replaced 5 s later. */
    int QOS_MEASUREMENT = 0;

    /** QoS 1: "at least once", re-sent until the broker confirms. Used for commands and acks. */
    int QOS_COMMAND = 1;

    void publish(String topic, byte[] payload, int qos);

    /** Called for each message received on a subscribed topic. */
    @FunctionalInterface
    interface Handler {
        void onMessage(String topic, byte[] payload);
    }

    void subscribe(String topicFilter, int qos, Handler handler);
}
