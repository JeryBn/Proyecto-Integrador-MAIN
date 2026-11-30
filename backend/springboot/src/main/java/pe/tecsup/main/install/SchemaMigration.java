package pe.tecsup.main.install;

import java.nio.charset.StandardCharsets;
import org.flywaydb.core.Flyway;

/** Runs the packaged migrations without starting the application or its scheduled tasks. */
public final class SchemaMigration {
    private SchemaMigration() { }

    public static void main(String[] args) throws Exception {
        if (args.length != 1 || !(args[0].equals("26") || args[0].equals("27"))) {
            throw new IllegalArgumentException("Expected migration target 26 or 27");
        }
        String password = new String(System.in.readAllBytes(), StandardCharsets.UTF_8).strip();
        if (password.isEmpty()) {
            throw new IllegalArgumentException("Missing migration credential on stdin");
        }
        Flyway.configure()
                .dataSource(System.getenv("MAIN_DB_URL"), "colegia_flyway", password)
                .cleanDisabled(true)
                .target(args[0])
                .load().migrate();
    }
}
