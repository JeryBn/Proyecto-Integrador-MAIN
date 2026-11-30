package pe.tecsup.main.community;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.annotation.Order;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;
import javax.sql.DataSource;

@Component @Order(0)
public class IdentityBootstrap implements ApplicationRunner {
 private final IdentityService identities;private final JdbcTemplate db;private final DataSource source;
 private final PasswordEncoder encoder;
 @Value("${main.demo.enabled:false}") private boolean demo;
 public IdentityBootstrap(IdentityService identities,JdbcTemplate db,DataSource source,PasswordEncoder encoder){
  this.identities=identities;this.db=db;this.source=source;this.encoder=encoder;
 }
 @Override public void run(ApplicationArguments arguments){
  if(demo){
   if(db.queryForObject("SELECT COUNT(*) FROM alumno",Long.class)==0)
    new ResourceDatabasePopulator(new ClassPathResource("data.sql")).execute(source);
   for(var row:db.queryForList("SELECT id,usuario,nombre FROM alumno WHERE usuario IN ('alumno','otro','vacio')")){
    String username=(String)row.get("usuario");
    identities.bootstrapDemoStudent(username,(String)row.get("nombre"),encoder.encode("MainDemo2026!"),((Number)row.get("id")).longValue());
   }
  }
 }
}
