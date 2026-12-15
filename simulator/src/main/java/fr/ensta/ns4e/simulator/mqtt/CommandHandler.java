package fr.ensta.ns4e.simulator.mqtt;

import com.fasterxml.jackson.core.JsonProcessingException;
import fr.ensta.ns4e.simulator.Json;
import fr.ensta.ns4e.simulator.model.ActuatorBinding;
import fr.ensta.ns4e.simulator.model.StationModel;
import java.io.IOException;
import java.time.Clock;
import java.time.temporal.ChronoUnit;
import java.util.Optional;
import java.util.OptionalLong;
import java.util.logging.Logger;

/**
 * Receives the commands of the agents ({@code .../{actuator}/cmd}), switches the machine,
 * and answers on {@code .../{actuator}/ack} with "executed" or "rejected" + a reason.
 *
 * <p>Every command gets an answer when its actuator can be identified, so the agents
 * never wait for nothing. A command is refused when:
 * <ul>
 *   <li>the actuator id in the topic and in the message differ (a forged or buggy message);</li>
 *   <li>the actuator is not one of this station's;</li>
 *   <li>the command is not listed in the actuator's configuration ("commands");</li>
 *   <li>the command is listed but not simulated (only ON and OFF are).</li>
 * </ul>
 */
public final class CommandHandler implements MessageBus.Handler {

    private static final Logger LOG = Logger.getLogger(CommandHandler.class.getName());

    private final StationModel station;
    private final MessageBus bus;
    private final Clock clock;

    public CommandHandler(StationModel station, MessageBus bus, Clock clock) {
        this.station = station;
        this.bus = bus;
        this.clock = clock;
    }

    @Override
    public void onMessage(String topic, byte[] payload) {
        OptionalLong topicActuator = Topics.actuatorIdOf(topic);
        if (topicActuator.isEmpty()) {
            LOG.warning(() -> "Topic de commande mal formé, ignoré : " + topic);
            return;
        }

        Messages.Command command;
        try {
            command = Json.MAPPER.readValue(payload, Messages.Command.class);
        } catch (IOException error) {
            String reason = error instanceof JsonProcessingException json ? json.getOriginalMessage() : error.getMessage();
            reject(topic, topicActuator.getAsLong(), null, null, "message JSON illisible : " + reason);
            return;
        }

        Long actuatorId = command.actuatorId();
        if (actuatorId == null || actuatorId != topicActuator.getAsLong()) {
            reject(topic, topicActuator.getAsLong(), command.command(), command.behaviorId(),
                    "actuator_id du message différent de celui du topic");
            return;
        }

        Optional<ActuatorBinding> binding = station.actuator(actuatorId);
        if (binding.isEmpty()) {
            reject(topic, actuatorId, command.command(), command.behaviorId(), "actionneur inconnu de ce simulateur");
            return;
        }
        if (command.command() == null || !binding.get().allowedCommands().contains(command.command())) {
            reject(topic, actuatorId, command.command(), command.behaviorId(),
                    "commande non autorisée par la configuration de l'actionneur " + binding.get().allowedCommands());
            return;
        }

        switch (command.command()) {
            case "ON" -> binding.get().equipment().switchTo(true);
            case "OFF" -> binding.get().equipment().switchTo(false);
            default -> {
                reject(topic, actuatorId, command.command(), command.behaviorId(), "commande non simulée");
                return;
            }
        }
        LOG.info(() -> "Commande " + command.command() + " exécutée sur \"" + binding.get().equipment().name() + "\"");
        sendAck(topic, new Messages.Ack(actuatorId, command.command(), command.behaviorId(),
                Messages.Ack.EXECUTED, null, clock.instant().truncatedTo(ChronoUnit.MILLIS).toString()));
    }

    private void reject(String topic, long actuatorId, String command, Long behaviorId, String reason) {
        LOG.warning(() -> "Commande refusée (actionneur " + actuatorId + ") : " + reason);
        sendAck(topic, new Messages.Ack(actuatorId, command, behaviorId, Messages.Ack.REJECTED, reason, null));
    }

    private void sendAck(String commandTopic, Messages.Ack ack) {
        try {
            bus.publish(Topics.ackFor(commandTopic), Json.MAPPER.writeValueAsBytes(ack), MessageBus.QOS_COMMAND);
        } catch (JsonProcessingException error) {
            // Cannot happen with this simple record; kept explicit rather than silent.
            throw new IllegalStateException("Accusé impossible à écrire en JSON", error);
        }
    }
}
