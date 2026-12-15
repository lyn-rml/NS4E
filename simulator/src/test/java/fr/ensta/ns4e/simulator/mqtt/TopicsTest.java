package fr.ensta.ns4e.simulator.mqtt;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import fr.ensta.ns4e.simulator.TestData;
import fr.ensta.ns4e.simulator.api.NodeConfig;
import java.util.List;
import org.junit.jupiter.api.Test;

/** The 7-level convention: ns4e/{company}/{zone}/{station}/{equipment}/{id}/{kind}. */
class TopicsTest {

    private final NodeConfig station = TestData.demoStation();

    @Test
    void sensorOnAPump() {
        assertEquals("ns4e/1/1/2/13/25/data", Topics.sensorData(station, 13L, 25));
    }

    @Test
    void sensorOnTheStationUsesUnderscore() {
        assertEquals("ns4e/1/1/2/_/27/data", Topics.sensorData(station, null, 27));
    }

    @Test
    void sensorOnAZoneHasNoStationLevel() {
        NodeConfig zone = new NodeConfig(1, 1, null, "zone", "Zone Nord", null, List.of(), List.of(), List.of(), List.of());
        assertEquals("ns4e/1/1/_/_/9/data", Topics.sensorData(zone, null, 9));
    }

    @Test
    void commandFilterCoversOnlyThisStation() {
        assertEquals("ns4e/1/1/2/+/+/cmd", Topics.commandFilter(station));
    }

    @Test
    void ackAnswersOnTheSameActuator() {
        assertEquals("ns4e/1/1/2/13/33/ack", Topics.ackFor("ns4e/1/1/2/13/33/cmd"));
    }

    @Test
    void actuatorIdIsReadFromAWellFormedTopicOnly() {
        assertEquals(33, Topics.actuatorIdOf("ns4e/1/1/2/13/33/cmd").getAsLong());
        assertTrue(Topics.actuatorIdOf("ns4e/1/2/13/33/cmd").isEmpty());    // 6 levels
        assertTrue(Topics.actuatorIdOf("ns4e/1/1/2/13/x/cmd").isEmpty());   // not a number
        assertTrue(Topics.actuatorIdOf("ns4e/1/1/2/13/33/data").isEmpty()); // not a command
    }
}
