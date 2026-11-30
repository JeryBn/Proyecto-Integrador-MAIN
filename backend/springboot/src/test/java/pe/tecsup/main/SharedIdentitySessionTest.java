package pe.tecsup.main;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpSession;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextImpl;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.context.HttpSessionSecurityContextRepository;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.transaction.annotation.Transactional;
import pe.tecsup.main.community.SharedIdentity;
import java.util.List;
import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.security.test.web.servlet.response.SecurityMockMvcResultMatchers.authenticated;
import static org.springframework.security.test.web.servlet.response.SecurityMockMvcResultMatchers.unauthenticated;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestBuilders.formLogin;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.redirectedUrl;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;

@SpringBootTest @AutoConfigureMockMvc @Transactional
class SharedIdentitySessionTest {
 @Autowired MockMvc mvc; @Autowired JdbcTemplate db;
 @Autowired PasswordEncoder encoder;
 private static final String PASSWORD="SyntheticSchoolSession2026!";

 @ParameterizedTest
 @ValueSource(strings={"ALUMNO","DOCENTE","FAMILIAR"})
 void schoolRolesAuthenticateAndKeepAccess(String role)throws Exception{
  insert(role,true);
  var result=mvc.perform(formLogin("/login").user("boundary_user").password(PASSWORD))
   .andExpect(redirectedUrl("/")).andExpect(authenticated().withRoles(role)).andReturn();
  mvc.perform(get("/api/perfil").session((MockHttpSession)result.getRequest().getSession(false)))
   .andExpect(status().isOk()).andExpect(jsonPath("$.usuario").value("boundary_user"));
 }

 @ParameterizedTest
 @ValueSource(strings={"ADMIN","REVIEWER","OTHER"})
 void validOperatorCredentialsNeverEstablishSchoolIdentity(String role)throws Exception{
  insert(role,true);
  rejectedLogin("boundary_user",PASSWORD);
 }

 @Test void disabledWrongAndUnknownCredentialsShareTheSameFailure()throws Exception{
  insert("DOCENTE",false);
  rejectedLogin("boundary_user",PASSWORD);
  db.update("UPDATE main_user SET enabled=TRUE WHERE username='boundary_user'");
  rejectedLogin("boundary_user","incorrecta");
  rejectedLogin("missing_user",PASSWORD);
 }

 @ParameterizedTest
 @ValueSource(strings={"ADMIN","REVIEWER","OTHER"})
 void preexistingOperatorSessionIsInvalidatedEvenWithMatchingSqlIdentity(String role)throws Exception{
  String hash=insert(role,true);
  var principal=new SharedIdentity("boundary_user",hash,true,List.of(new SimpleGrantedAuthority("ROLE_"+role)));
  var session=new MockHttpSession();
  session.setAttribute(HttpSessionSecurityContextRepository.SPRING_SECURITY_CONTEXT_KEY,
   new SecurityContextImpl(UsernamePasswordAuthenticationToken.authenticated(principal,null,principal.getAuthorities())));
  mvc.perform(get("/api/perfil").session(session)).andExpect(status().isUnauthorized())
   .andExpect(jsonPath("$.error.code").value("SESSION_EXPIRED")).andExpect(unauthenticated());
  assertTrue(session.isInvalid());
 }

 private String insert(String role,boolean enabled){
  String hash=encoder.encode(PASSWORD);
  db.update("INSERT INTO main_user(username,display_name,role,password_hash,enabled) VALUES('boundary_user','Cuenta de prueba',?,?,?)",role,hash,enabled);
  return hash;
 }

 private void rejectedLogin(String username,String password)throws Exception{
  var anonymousSession=new MockHttpSession();
  var result=mvc.perform(post("/login").session(anonymousSession).with(csrf()).param("username",username).param("password",password))
   .andExpect(redirectedUrl("/login.html?error")).andExpect(unauthenticated()).andReturn();
  var session=(MockHttpSession)result.getRequest().getSession(false);
  assertNotNull(session);
  assertNull(session.getAttribute(HttpSessionSecurityContextRepository.SPRING_SECURITY_CONTEXT_KEY));
  mvc.perform(get("/api/perfil").session(session)).andExpect(status().isUnauthorized()).andExpect(unauthenticated());
 }
 MockHttpSession login() throws Exception {
  return (MockHttpSession)mvc.perform(formLogin("/login").user("alumno").password("MainDemo2026!"))
   .andExpect(status().is3xxRedirection()).andReturn().getRequest().getSession(false);
 }
 @Test void sqlPasswordChangeRevokesExistingAuthenticatedSession() throws Exception {
  var session=login();mvc.perform(get("/api/perfil").session(session)).andExpect(status().isOk());
  db.update("UPDATE main_user SET password_hash=? WHERE username='alumno'",new org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder().encode("OtherSynthetic2026!"));
  mvc.perform(get("/api/perfil").session(session)).andExpect(status().isUnauthorized());
 }
 @Test void sqlDisableRevokesExistingAuthenticatedSession() throws Exception {
  var session=login();db.update("UPDATE main_user SET enabled=FALSE WHERE username='alumno'");
  mvc.perform(get("/api/actividades/pendientes").session(session)).andExpect(status().isUnauthorized());
 }
 @Test void sqlRoleChangeRevokesPreviousPrivileges() throws Exception {
  var session=login();db.update("UPDATE main_user SET role='FAMILIAR' WHERE username='alumno'");
  mvc.perform(get("/api/actividades/1").session(session)).andExpect(status().isUnauthorized());
 }
 @Test void staleWebIdentityCannotReadOrWriteAsAnotherAccount() throws Exception {
  var session=login();
  mvc.perform(get("/api/perfil").session(session).header("X-MAIN-Expected-User","otro")).andExpect(status().isConflict());
  mvc.perform(put("/api/v1/preferences").session(session).with(csrf()).header("X-MAIN-Expected-User","otro")
    .contentType("application/json").content("{\"darkTheme\":true,\"notifications\":false,\"statusAudience\":\"PRIVATE\"}")).andExpect(status().isConflict());
  mvc.perform(get("/api/perfil").session(session).header("X-MAIN-Expected-User","alumno")).andExpect(status().isOk());
 }
}
