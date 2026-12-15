package fr.ensta.ns4e.simulator.mqtt;

import fr.ensta.ns4e.simulator.api.NodeConfig;
import java.util.OptionalLong;

/**
 * Builds and reads the MQTT topics of the NS4E convention (docs/Demo_1, section MQTT):
 *
 * <pre>
 *   ns4e/{company}/{zone}/{station}/{equipment}/{sensor|actuator}/{data|cmd|ack}
 * </pre>
 * Database ids only, always 7 levels, "_" for a missing level. The fixed depth is
 * what lets the broker's ACL and the subscribers use "+" (exactly one level).
 */
public final class Topics {

    static final String ROOT = "ns4e";
    static final String NONE = "_";
    static final int LEVELS = 7;
    private static final int ID_LEVEL = 5; // index of {sensor|actuator}

    private Topics() {
    }

    /** Topic of a sensor's measurements. {@code equipmentId} is null for a sensor on the node itself. */
    public static String sensorData(NodeConfig node, Long equipmentId, long sensorId) {
        return prefix(node) + "/" + level(equipmentId) + "/" + sensorId + "/data";
    }

    /** Subscription filter for every command of the node's actuators (and only this node). */
    public static String commandFilter(NodeConfig node) {
        return prefix(node) + "/+/+/cmd";
    }

    /** The ack topic that answers a command topic: same 6 first levels, then "ack". */
    public static String ackFor(String commandTopic) {
        return commandTopic.substring(0, commandTopic.lastIndexOf('/')) + "/ack";
    }

    /**
     * The actuator id written in a command topic, if the topic has the expected shape
     * (7 levels, ending with "cmd").
     */
    public static OptionalLong actuatorIdOf(String commandTopic) {
        String[] levels = commandTopic.split("/", -1);
        if (levels.length != LEVELS || !"cmd".equals(levels[LEVELS - 1])) {
            return OptionalLong.empty();
        }
        try {
            return OptionalLong.of(Long.parseLong(levels[ID_LEVEL]));
        } catch (NumberFormatException error) {
            return OptionalLong.empty();
        }
    }

    /**
     * The first 4 levels: ns4e/{company}/{zone}/{station}.
     * A station's zone is its parent; a zone has no station level ("_").
     */
    private static String prefix(NodeConfig node) {
        long zoneId = node.isStation() ? node.parentId() : node.id();
        String station = node.isStation() ? Long.toString(node.id()) : NONE;
        return ROOT + "/" + node.companyId() + "/" + zoneId + "/" + station;
    }

    private static String level(Long id) {
        return id == null ? NONE : id.toString();
    }
}
