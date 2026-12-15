package fr.ensta.ns4e.simulator;

import com.fasterxml.jackson.databind.JsonNode;
import fr.ensta.ns4e.simulator.mqtt.MessageBus;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.util.ArrayList;
import java.util.List;

/** An in-memory MessageBus: remembers what was published, no broker needed. */
public final class FakeBus implements MessageBus {

    public record Published(String topic, JsonNode json, int qos) {
    }

    public final List<Published> published = new ArrayList<>();

    @Override
    public void publish(String topic, byte[] payload, int qos) {
        try {
            published.add(new Published(topic, Json.MAPPER.readTree(payload), qos));
        } catch (IOException error) {
            throw new UncheckedIOException(error);
        }
    }

    @Override
    public void subscribe(String topicFilter, int qos, Handler handler) {
        // Tests call the handler directly.
    }

    public Published last() {
        return published.get(published.size() - 1);
    }
}
