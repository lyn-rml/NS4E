package fr.ensta.ns4e.simulator.mqtt;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.logging.Level;
import java.util.logging.Logger;
import org.eclipse.paho.client.mqttv3.IMqttDeliveryToken;
import org.eclipse.paho.client.mqttv3.MqttCallbackExtended;
import org.eclipse.paho.client.mqttv3.MqttClient;
import org.eclipse.paho.client.mqttv3.MqttConnectOptions;
import org.eclipse.paho.client.mqttv3.MqttException;
import org.eclipse.paho.client.mqttv3.MqttMessage;
import org.eclipse.paho.client.mqttv3.MqttTopic;
import org.eclipse.paho.client.mqttv3.persist.MemoryPersistence;

/**
 * The real MessageBus: a connection to Mosquitto with the Eclipse Paho client.
 *
 * <p>If the broker restarts, Paho reconnects by itself; this class then subscribes again
 * (the broker forgets subscriptions of a "clean session"). While disconnected, publishing
 * fails and is logged: measurements are replaced 5 s later, so nothing is queued.
 */
public final class MqttGateway implements MessageBus, AutoCloseable {

    private static final Logger LOG = Logger.getLogger(MqttGateway.class.getName());
    private static final int KEEP_ALIVE_SECONDS = 30;

    private record Subscription(int qos, Handler handler) {
    }

    private final MqttClient client;
    private final MqttConnectOptions options;
    // Written by the main thread, read by Paho's threads: a concurrent map is safe for both.
    private final Map<String, Subscription> subscriptions = new ConcurrentHashMap<>();

    /**
     * @param clientId unique name of this connection on the broker (two clients with the
     *                 same id would keep disconnecting each other)
     */
    public MqttGateway(String host, int port, String user, String password, String clientId) throws MqttException {
        // MemoryPersistence: in-flight messages are kept in memory, not in files on disk.
        this.client = new MqttClient("tcp://" + host + ":" + port, clientId, new MemoryPersistence());
        this.options = new MqttConnectOptions();
        options.setUserName(user);
        options.setPassword(password.toCharArray());
        options.setAutomaticReconnect(true);
        options.setCleanSession(true);
        options.setKeepAliveInterval(KEEP_ALIVE_SECONDS);
        client.setCallback(new Callback());
    }

    /**
     * Connect to the broker.
     *
     * @throws MqttException e.g. code 5 (not authorised) if the password is wrong
     */
    public void connect() throws MqttException {
        client.connect(options);
        LOG.info(() -> "Connecté au broker " + client.getServerURI() + " (" + options.getUserName() + ")");
    }

    @Override
    public void publish(String topic, byte[] payload, int qos) {
        try {
            client.publish(topic, payload, qos, false);
        } catch (MqttException error) {
            // A lost measurement is replaced 5 s later: log and keep the simulation running.
            LOG.warning(() -> "Publication impossible sur " + topic + " : " + error.getMessage());
        }
    }

    @Override
    public void subscribe(String topicFilter, int qos, Handler handler) {
        subscriptions.put(topicFilter, new Subscription(qos, handler));
        try {
            client.subscribe(topicFilter, qos);
            LOG.info(() -> "Abonné à " + topicFilter);
        } catch (MqttException error) {
            throw new IllegalStateException("Abonnement refusé sur " + topicFilter + " : " + error.getMessage(), error);
        }
    }

    @Override
    public void close() {
        try {
            if (client.isConnected()) {
                client.disconnect();
            }
            client.close();
        } catch (MqttException error) {
            LOG.log(Level.WARNING, "Fermeture MQTT incomplète", error);
        }
    }

    /** Paho calls these methods from its own threads. */
    private final class Callback implements MqttCallbackExtended {

        @Override
        public void connectComplete(boolean reconnect, String serverUri) {
            if (!reconnect) {
                return;
            }
            LOG.info("Reconnecté au broker : réabonnement.");
            subscriptions.forEach((filter, subscription) -> {
                try {
                    client.subscribe(filter, subscription.qos());
                } catch (MqttException error) {
                    LOG.warning(() -> "Réabonnement impossible à " + filter + " : " + error.getMessage());
                }
            });
        }

        @Override
        public void connectionLost(Throwable cause) {
            LOG.warning(() -> "Connexion au broker perdue (" + cause.getMessage() + ") : reconnexion automatique.");
        }

        @Override
        public void messageArrived(String topic, MqttMessage message) {
            subscriptions.forEach((filter, subscription) -> {
                if (MqttTopic.isMatched(filter, topic)) {
                    try {
                        subscription.handler().onMessage(topic, message.getPayload());
                    } catch (RuntimeException error) {
                        // An exception escaping here would make Paho DISCONNECT the client.
                        LOG.log(Level.SEVERE, "Erreur en traitant un message sur " + topic, error);
                    }
                }
            });
        }

        @Override
        public void deliveryComplete(IMqttDeliveryToken token) {
            // Nothing to do: QoS handling is done by Paho.
        }
    }
}
