package fr.ensta.ns4e.simulator.api;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/**
 * ApiClient against a tiny local HTTP server (built into the JDK): checks the URL, the
 * service-key header, the JSON mapping, and the error messages. No real API needed.
 */
class ApiClientTest {

    /** A trimmed answer of GET /nodes/2/config, in the API's exact format (decimals as strings). */
    private static final String CONFIG_JSON = """
            {"id": 2, "company_id": 1, "parent_id": 1, "node_type": "station",
             "name": "Station de pompage", "mission": "pompage d'eau", "unknown_future_field": true,
             "requirements": [{"id": 1, "location_node_id": 2, "metric": "debit", "operator": ">=",
                               "target_value": "80", "unit": "m3/h", "aggregation": "sum", "enabled": true}],
             "sensors": [{"id": 7, "location_node_id": 2, "equipment_id": null, "name": "Pression station",
                          "external_id": "station-pression", "measured_quantity": "pression", "unit": "bar",
                          "behavior": "periodique", "sampling_interval_s": 5, "degraded": false, "thresholds": []}],
             "equipment": [{"id": 3, "location_node_id": 2, "name": "Pompe 1", "service": "pompe",
                            "operating_parameters": {"puissance_electrique": 15, "debit": 40},
                            "sensors": [], "actuators": [{"id": 1, "equipment_id": 3, "name": "Relais pompe 1",
                            "external_id": "pompe-1-relais", "configuration": {"commands": [
                              {"command": "ON", "form": "button"}, {"command": "OFF", "form": "button"}]}}]}],
             "energy_objectives": [], "energy_baselines": [], "stations": []}
            """;

    private HttpServer server;
    private final AtomicReference<String> receivedKey = new AtomicReference<>();
    private int status = 200;

    @BeforeEach
    void startServer() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0); // port 0 = any free port
        server.createContext("/api/v1/nodes/2/config", exchange -> {
            receivedKey.set(exchange.getRequestHeaders().getFirst(ApiClient.SERVICE_KEY_HEADER));
            byte[] body = (status == 200 ? CONFIG_JSON : "{}").getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(status, body.length);
            try (OutputStream out = exchange.getResponseBody()) {
                out.write(body);
            }
        });
        server.start();
    }

    @AfterEach
    void stopServer() {
        server.stop(0);
    }

    private ApiClient client() {
        return new ApiClient(URI.create("http://127.0.0.1:" + server.getAddress().getPort() + "/api/v1/"), "secret-key");
    }

    @Test
    void readsTheConfigWithTheServiceKey() throws ApiException {
        NodeConfig node = client().fetchNodeConfig(2);

        assertEquals("secret-key", receivedKey.get());
        assertEquals("Station de pompage", node.name());
        assertTrue(node.isStation());
        assertEquals(80.0, node.enabledRequirement("debit").orElseThrow().targetValue());
        assertEquals(15.0, node.equipment().get(0).numericParameter("puissance_electrique"));
        assertEquals("bar", node.sensors().get(0).unit());
        assertEquals(5, node.sensors().get(0).samplingIntervalS());
        assertEquals(java.util.List.of("ON", "OFF"), node.equipment().get(0).actuators().get(0).allowedCommands());
    }

    @Test
    void refusedKeyGivesAClearMessage() {
        status = 401;
        ApiException error = assertThrows(ApiException.class, () -> client().fetchNodeConfig(2));
        assertTrue(error.getMessage().contains("NS4E_SIMULATOR_API_KEY"));
    }

    @Test
    void unreachableApiGivesAClearMessage() {
        ApiClient nowhere = new ApiClient(URI.create("http://127.0.0.1:1/api/v1"), "k");
        ApiException error = assertThrows(ApiException.class, () -> nowhere.fetchNodeConfig(2));
        assertTrue(error.getMessage().contains("injoignable"));
    }
}
