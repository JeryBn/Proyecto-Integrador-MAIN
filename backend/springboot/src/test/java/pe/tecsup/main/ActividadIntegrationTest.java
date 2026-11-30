package pe.tecsup.main;
import java.time.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.security.test.context.support.WithMockUser;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestBuilders.formLogin;
import static org.hamcrest.Matchers.*;
@SpringBootTest @AutoConfigureMockMvc
class ActividadIntegrationTest {
 @Autowired MockMvc mvc;
 @Autowired JdbcTemplate db;
 private static final ZoneId LIMA=ZoneId.of("America/Lima");
 @TestConfiguration
 static class FixedClock {
  @Bean @Primary Clock activityClock(){return Clock.fixed(Instant.parse("2027-01-01T05:00:00Z"),LIMA);}
 }

 @ParameterizedTest
 @CsvSource({
  "2027-01-01T12:00:00,2027-01-01T17:00:00Z,false",
  "2027-01-01T15:30:00,2027-01-01T20:30:00Z,false",
  "2026-12-31T23:59:59,2027-01-01T04:59:59Z,true",
  "2027-01-01T00:00:00,2027-01-01T05:00:00Z,false",
  "2027-01-01T00:00:01,2027-01-01T05:00:01Z,false"
 })
 @Transactional @WithMockUser(username="alumno",roles="ALUMNO")
 void deadlineRendersLocalLimaAndKeepsItsInstant(String local,String utc,boolean overdue)throws Exception{
  org.junit.jupiter.api.Assertions.assertEquals(Instant.parse(utc),LocalDateTime.parse(local).atZone(LIMA).toInstant());
  db.update("INSERT INTO actividad VALUES(9901,1,'Prueba','Prueba',?)",LocalDateTime.parse(local));
  mvc.perform(get("/api/actividades/9901")).andExpect(status().isOk())
   .andExpect(jsonPath("$.fechaLimite").value(local)).andExpect(jsonPath("$.vencida").value(overdue));
 }

 @ParameterizedTest @CsvSource({"2026-12-31T22:59:00", "2027-01-01T00:00:00"})
 @Transactional @WithMockUser(username="alumno",roles="ALUMNO")
 void existingDeliveryCompletesAnActivityRegardlessOfDeliveryTime(String deliveredAt)throws Exception{
  db.update("INSERT INTO actividad VALUES(9902,1,'Prueba','Prueba',?)",LocalDateTime.parse("2026-12-31T23:59:00"));
  db.update("INSERT INTO entrega VALUES(1,9902,?)",LocalDateTime.parse(deliveredAt));
  mvc.perform(get("/api/actividades/9902")).andExpect(status().isOk())
   .andExpect(jsonPath("$.completada").value(true)).andExpect(jsonPath("$.vencida").value(false));
  mvc.perform(get("/api/actividades/pendientes")).andExpect(jsonPath("$[*].id",not(hasItem(9902))));
 }
 @Test void anonymousRejected()throws Exception{mvc.perform(get("/api/actividades/pendientes")).andExpect(status().isUnauthorized());}
 @Test void faviconIsPublic()throws Exception{mvc.perform(get("/favicon.ico")).andExpect(status().isOk()).andExpect(content().contentType("image/svg+xml"));}
 @Test @WithMockUser(username="alumno",roles="ALUMNO") void listIsScopedAndExcludesCompleted()throws Exception{
  mvc.perform(get("/api/actividades/pendientes")).andExpect(status().isOk()).andExpect(jsonPath("$",hasSize(3)))
   .andExpect(jsonPath("$[*].id",contains(3,1,2))).andExpect(jsonPath("$[*].completada",everyItem(is(false))));
 }
 @Test @WithMockUser(username="alumno",roles="ALUMNO") void detailHasRequiredFields()throws Exception{
  mvc.perform(get("/api/actividades/1")).andExpect(status().isOk()).andExpect(jsonPath("$.titulo").value("Primer avance de MAIN"))
   .andExpect(jsonPath("$.descripcion",not(emptyString()))).andExpect(jsonPath("$.curso",not(emptyString()))).andExpect(jsonPath("$.docente",not(emptyString()))).andExpect(jsonPath("$.fechaLimite").value("2026-10-06T15:30:00"));
 }
 @Test @WithMockUser(username="alumno",roles="ALUMNO") void otherCourseIsHidden()throws Exception{mvc.perform(get("/api/actividades/5")).andExpect(status().isNotFound());}
 @Test @WithMockUser(username="alumno",roles="ALUMNO") void unknownIsHidden()throws Exception{mvc.perform(get("/api/actividades/999")).andExpect(status().isNotFound())
  .andExpect(jsonPath("$.error.code").value("NOT_FOUND")).andExpect(jsonPath("$.error.message").value("El contenido no existe o no está disponible para tu cuenta."));}
 @Test @WithMockUser(username="alumno",roles="ALUMNO") void malformedIdHasStableErrorContract()throws Exception{mvc.perform(get("/api/actividades/no-es-un-id"))
  .andExpect(status().isBadRequest()).andExpect(jsonPath("$.error.code").value("INVALID_REQUEST"));}
 @Test @WithMockUser(username="vacio",roles="ALUMNO") void emptyState()throws Exception{mvc.perform(get("/api/actividades/pendientes")).andExpect(status().isOk()).andExpect(content().json("[]"));}
 @Test @WithMockUser(username="otro",roles="ALUMNO") void secondUserSeesOnlyOwnCourse()throws Exception{
 mvc.perform(get("/api/actividades/pendientes")).andExpect(jsonPath("$",hasSize(1))).andExpect(jsonPath("$[0].id").value(5));
 mvc.perform(get("/api/actividades/1")).andExpect(status().isNotFound());
 }
 @Test void correctCredentialsLogin()throws Exception{mvc.perform(formLogin("/login").user("alumno").password("MainDemo2026!")).andExpect(status().is3xxRedirection()).andExpect(redirectedUrl("/"));}
 @Test void wrongPasswordRejected()throws Exception{mvc.perform(formLogin("/login").user("alumno").password("wrong")).andExpect(redirectedUrl("/login.html?error"));}
 @Test @WithMockUser(username="alumno",roles="ALUMNO") void logoutRequiresCsrf()throws Exception{mvc.perform(post("/logout")).andExpect(status().isForbidden());}
}
