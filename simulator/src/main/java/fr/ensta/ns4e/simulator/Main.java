package fr.ensta.ns4e.simulator;

import fr.ensta.ns4e.simulator.api.ApiClient;
import fr.ensta.ns4e.simulator.api.ApiException;
import fr.ensta.ns4e.simulator.api.NodeConfig;
import fr.ensta.ns4e.simulator.model.Noise;
import fr.ensta.ns4e.simulator.model.StationModel;
import fr.ensta.ns4e.simulator.mqtt.CommandHandler;
import fr.ensta.ns4e.simulator.mqtt.MessageBus;
import fr.ensta.ns4e.simulator.mqtt.MqttGateway;
import fr.ensta.ns4e.simulator.mqtt.Topics;
import fr.ensta.ns4e.simulator.scenario.Scenario;
import fr.ensta.ns4e.simulator.scenario.ScenarioRunner;
import java.nio.file.Path;
import java.time.Clock;
import java.util.Optional;
import java.util.OptionalLong;
import java.util.concurrent.CountDownLatch;
import java.util.logging.Logger;
import org.eclipse.paho.client.mqttv3.MqttException;

/**
 * Command-line entry point of the NS4E simulator.
 *
 * <pre>
 *   java -jar target/simulator.jar --node 2                 run Démo 1 on station 2
 *   java -jar target/simulator.jar --node 2 --summary       show what would be simulated, then exit
 *   options: --scenario file.json   --seed 42
 * </pre>
 * Stop with Ctrl+C.
 */
public final class Main {

    static {
        // One line per log message: "10:04:05 INFO Commande OFF exécutée sur ...".
        // Must be set before the first logger is used.
        System.setProperty("java.util.logging.SimpleFormatter.format", "%1$tT %4$s %5$s%6$s%n");
    }

    private static final Logger LOG = Logger.getLogger(Main.class.getName());

    private static final String USAGE = """
            Usage : java -jar simulator.jar --node <id> [--scenario <fichier.json>] [--seed <nombre>] [--summary]
              --node      id de la station à simuler (GET /api/v1/nodes/{id}/config)
              --scenario  scénario JSON (défaut : démo 1, pompe 3 ON à t = 4 min)
              --seed      graine du bruit, pour rejouer exactement les mêmes valeurs
              --summary   affiche la station chargée puis s'arrête""";

    /** Parsed command-line options. */
    record Options(long nodeId, Optional<Path> scenario, OptionalLong seed, boolean summaryOnly) {

        static Options parse(String[] args) {
            Long node = null;
            Path scenario = null;
            Long seed = null;
            boolean summary = false;
            for (int i = 0; i < args.length; i++) {
                switch (args[i]) {
                    case "--node" -> node = Long.parseLong(value(args, ++i, "--node"));
                    case "--scenario" -> scenario = Path.of(value(args, ++i, "--scenario"));
                    case "--seed" -> seed = Long.parseLong(value(args, ++i, "--seed"));
                    case "--summary" -> summary = true;
                    default -> throw new IllegalArgumentException("Option inconnue : " + args[i]);
                }
            }
            if (node == null) {
                throw new IllegalArgumentException("--node est obligatoire.");
            }
            return new Options(node, Optional.ofNullable(scenario),
                    seed == null ? OptionalLong.empty() : OptionalLong.of(seed), summary);
        }

        private static String value(String[] args, int index, String option) {
            if (index >= args.length) {
                throw new IllegalArgumentException(option + " attend une valeur.");
            }
            return args[index];
        }
    }

    private Main() {
    }

    public static void main(String[] args) {
        System.exit(run(args));
    }

    /**
     * @return the process exit code: 0 ok, 1 runtime problem, 2 bad command line
     */
    static int run(String[] args) {
        Options options;
        try {
            options = Options.parse(args);
        } catch (IllegalArgumentException error) { // includes NumberFormatException
            System.err.println(error.getMessage() + "\n" + USAGE);
            return 2;
        }

        try {
            Settings settings = Settings.load(System.getenv(), Path.of(""));
            NodeConfig node = new ApiClient(settings.apiBaseUrl(), settings.serviceKey()).fetchNodeConfig(options.nodeId());
            StationModel station = StationModel.from(node);
            System.out.println(station.summary());
            if (options.summaryOnly()) {
                return 0;
            }

            Scenario scenario = options.scenario().map(Scenario::load).orElseGet(Scenario::loadDefault);
            ScenarioRunner runner = new ScenarioRunner(scenario, station); // validated before connecting
            Noise noise = options.seed().isPresent() ? Noise.seeded(options.seed().getAsLong()) : Noise.random();
            runUntilStopped(settings, station, runner, noise);
            return 0;
        } catch (ApiException | IllegalArgumentException | IllegalStateException error) {
            LOG.severe(error.getMessage());
            return 1;
        } catch (MqttException error) {
            LOG.severe("Connexion au broker MQTT impossible (" + error.getMessage()
                    + ") : docker compose up -d, et les comptes MQTT du .env ?");
            return 1;
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
            return 0;
        }
    }

    /** Connect, subscribe to the commands, start the ticks, and wait for Ctrl+C. */
    private static void runUntilStopped(Settings settings, StationModel station, ScenarioRunner runner, Noise noise)
            throws MqttException, InterruptedException {
        Clock clock = Clock.systemUTC();
        String clientId = "ns4e-simulator-node-" + station.node().id();
        MqttGateway gateway = new MqttGateway(
                settings.mqttHost(), settings.mqttPort(), settings.mqttUser(), settings.mqttPassword(), clientId);
        gateway.connect();
        gateway.subscribe(Topics.commandFilter(station.node()), MessageBus.QOS_COMMAND,
                new CommandHandler(station, gateway, clock));

        Simulation simulation = new Simulation(station, runner, gateway, clock, noise);
        CountDownLatch stopped = new CountDownLatch(1);
        // Ctrl+C runs this hook: stop the ticks, close the MQTT connection cleanly.
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            // System.err, not the logger: java.util.logging shuts down in its own hook,
            // at the same time, so a log line written here may be lost.
            System.err.println("Arrêt du simulateur : connexion MQTT fermée.");
            simulation.close();
            gateway.close();
            stopped.countDown();
        }, "shutdown"));

        simulation.start();
        stopped.await(); // the main thread sleeps here until Ctrl+C
    }
}
