package pe.tecsup.main;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;

@TestConfiguration(proxyBeanMethods = false)
public class AdminTestFixture {
    @Bean
    ApplicationRunner insertTestAdmin(JdbcTemplate db, PasswordEncoder encoder,
                                      @Value("${test.admin.username}") String username,
                                      @Value("${test.admin.password:}") String password,
                                      @Value("${test.admin.password-hash:}") String hash) {
        return arguments -> {
            if (db.queryForObject("SELECT COUNT(*) FROM main_user WHERE username=?", Integer.class, username) == 0) {
                db.update("INSERT INTO main_user(username,display_name,role,password_hash,enabled) VALUES(?,?,'ADMIN',?,TRUE)",
                        username, username, hash.isBlank() ? encoder.encode(password) : hash);
            }
        };
    }
}
