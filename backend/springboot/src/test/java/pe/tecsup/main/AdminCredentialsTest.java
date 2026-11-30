package pe.tecsup.main;

import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.DefaultApplicationArguments;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.transaction.annotation.Transactional;

import pe.tecsup.main.community.IdentityBootstrap;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:admin_credentials_boundary;DB_CLOSE_DELAY=-1",
        "main.demo.enabled=false",
        "main.admin.username=obsolete_admin",
        "main.admin.password=SyntheticOldBootstrap2026!",
        "main.admin.password-hash=invalid-old-hash"
})
@Transactional
class AdminCredentialsTest {
    @Autowired JdbcTemplate db;
    @Autowired IdentityBootstrap bootstrap;
    @Autowired PasswordEncoder encoder;

    @Test
    void administratorIsAbsentEvenWithLegacyCredentialsConfigured() {
        assertEquals(0, db.queryForObject("SELECT COUNT(*) FROM main_user WHERE role='ADMIN'", Integer.class));
    }

    @ParameterizedTest
    @ValueSource(booleans = {true, false})
    void rerunningIdentityBootstrapPreservesExistingAdminCredentialsAndState(boolean enabled) {
        var hash = encoder.encode("SyntheticExistingAdmin2026!");
        db.update("""
                INSERT INTO main_user(username,display_name,role,password_hash,enabled,archived,password_change_required)
                VALUES('obsolete_admin','Existing operator','ADMIN',?,?,?,TRUE)
                """, hash, enabled, !enabled);
        var before = storedIdentity();
        bootstrap.run(new DefaultApplicationArguments());
        assertEquals(before, storedIdentity());
        assertTrue(encoder.matches("SyntheticExistingAdmin2026!", (String) storedIdentity().get("password_hash")));
    }

    @Test
    void rerunningIdentityBootstrapDoesNotPromoteExistingSchoolAccount() {
        db.update("""
                INSERT INTO main_user(username,display_name,role,password_hash,enabled)
                VALUES('obsolete_admin','School account','FAMILIAR',?,TRUE)
                """, encoder.encode("SyntheticSchoolAccount2026!"));
        var before = storedIdentity();
        bootstrap.run(new DefaultApplicationArguments());
        assertEquals(before, storedIdentity());
        assertEquals("FAMILIAR", storedIdentity().get("role"));
    }

    private Map<String, Object> storedIdentity() {
        return db.queryForMap("""
                SELECT role,display_name,password_hash,enabled,archived,password_change_required
                FROM main_user WHERE username='obsolete_admin'
                """);
    }
}
