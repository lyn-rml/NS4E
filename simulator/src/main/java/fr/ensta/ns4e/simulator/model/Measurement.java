package fr.ensta.ns4e.simulator.model;

import java.time.Instant;

/**
 * One value of one sensor at one moment, ready to be published.
 *
 * @param topic MQTT topic, e.g. ns4e/1/1/2/3/5/data
 */
public record Measurement(long sensorId, String topic, double value, String unit, Instant measuredAt) {
}
