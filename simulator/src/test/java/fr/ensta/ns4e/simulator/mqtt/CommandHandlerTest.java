package fr.ensta.ns4e.simulator.mqtt;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import fr.ensta.ns4e.simulator.FakeBus;
import fr.ensta.ns4e.simulator.MutableClock;
import fr.ensta.ns4e.simulator.TestData;
import fr.ensta.ns4e.simulator.model.EquipmentModel;
import fr.ensta.ns4e.simulator.model.StationModel;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/** Commands from the agents: executed when valid, otherwise rejected WITH a reason. */
class CommandHandlerTest {

    private static final String PUMP_3_CMD = "ns4e/1/1/2/13/33/cmd";

    private FakeBus bus;
    private StationModel station;
    private EquipmentModel pump3;
    private CommandHandler handler;

    @BeforeEach
    void setUp() {
        bus = new FakeBus();
        station = StationModel.from(TestData.demoStation());
        pump3 = station.machineNamed("Pompe 3").orElseThrow();
        pump3.switchTo(true);
        handler = new CommandHandler(station, bus, new MutableClock(Instant.parse("2026-12-15T10:10:20Z")));
    }

    private void send(String topic, String json) {
        handler.onMessage(topic, json.getBytes(StandardCharsets.UTF_8));
    }

    @Test
    void offStopsThePumpAndAcknowledges() {
        send(PUMP_3_CMD, "{\"actuator_id\": 33, \"command\": \"OFF\", \"value\": null, \"behavior_id\": 41}");

        assertFalse(pump3.isOn());
        FakeBus.Published ack = bus.last();
        assertEquals("ns4e/1/1/2/13/33/ack", ack.topic());
        assertEquals(MessageBus.QOS_COMMAND, ack.qos());
        assertEquals("executed", ack.json().get("status").asText());
        assertEquals(41, ack.json().get("behavior_id").asLong());
        assertEquals("2026-12-15T10:10:20Z", ack.json().get("executed_at").asText());
        assertFalse(ack.json().has("reason")); // empty fields are not written
    }

    @Test
    void unknownActuatorIsRejected() {
        send("ns4e/1/1/2/13/99/cmd", "{\"actuator_id\": 99, \"command\": \"OFF\"}");

        assertTrue(pump3.isOn());
        assertEquals("rejected", bus.last().json().get("status").asText());
        assertTrue(bus.last().json().get("reason").asText().contains("inconnu"));
    }

    @Test
    void commandNotInTheConfigurationIsRejected() {
        station = StationModel.from(TestData.demoStation(List.of("ON"))); // OFF not allowed
        pump3 = station.machineNamed("Pompe 3").orElseThrow();
        pump3.switchTo(true);
        handler = new CommandHandler(station, bus, new MutableClock(Instant.EPOCH));

        send(PUMP_3_CMD, "{\"actuator_id\": 33, \"command\": \"OFF\"}");

        assertTrue(pump3.isOn());
        assertEquals("rejected", bus.last().json().get("status").asText());
    }

    @Test
    void topicAndMessageMustNameTheSameActuator() {
        EquipmentModel pump1 = station.machineNamed("Pompe 1").orElseThrow(); // OFF since setUp
        // Pump 3's topic, but the message names pump 1's actuator (31) and says ON.
        send(PUMP_3_CMD, "{\"actuator_id\": 31, \"command\": \"ON\"}");

        assertFalse(pump1.isOn()); // neither machine was touched
        assertTrue(pump3.isOn());
        assertEquals("rejected", bus.last().json().get("status").asText());
    }

    @Test
    void unreadableJsonIsRejectedNotCrashing() {
        send(PUMP_3_CMD, "{pas du json");

        assertTrue(pump3.isOn());
        assertEquals("rejected", bus.last().json().get("status").asText());
    }

    @Test
    void malformedTopicIsIgnored() {
        send("ns4e/1/2/13/33/cmd", "{\"actuator_id\": 33, \"command\": \"OFF\"}");

        assertTrue(pump3.isOn());
        assertTrue(bus.published.isEmpty());
    }
}
