package pe.tecsup.main.community;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.text.Normalizer;
import java.util.*;
import java.util.regex.Pattern;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.ConnectionCallback;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.http.HttpStatus;

@Service
public class AssistantService {
 private static final String INFERENCE_LOCK="colegia:ollama:inference";
 private static final Pattern PRIVATE_DATA;
 private static final Pattern RESTRICTED_CONTENT;
 static {
  try(var resource=AssistantService.class.getResourceAsStream("/assistant-safety.json")){
   var policy=new ObjectMapper().readTree(resource);
   PRIVATE_DATA=Pattern.compile(policy.required("privateData").textValue());
   RESTRICTED_CONTENT=Pattern.compile(policy.required("restrictedContent").textValue());
  }catch(IOException error){throw new ExceptionInInitializerError(error);}
 }
 static final String EDUCATIONAL_SCOPE_MESSAGE =
  "Soy el asistente educativo de COLEGIA. Puedo ayudarte con tus estudios, resolver dudas académicas y explicar conceptos escolares.";
 private static final Pattern PERSONAL_ACTION = Pattern.compile(
  "\\b(?:recomienda(?:me)?|sugiere(?:me)?|elige(?:me)?|escoge(?:me)?|busca(?:me)?|dime|quiero|necesito|debo|te recomiendo|te sugiero)\\b" +
  ".{0,95}\\b(?:reservar(?:l[oa]s?)?|reservame|reserva|contratar(?:l[oa]s?)?|contratame|comprar(?:l[oa]s?)?|comprame|compra|apostar|apuesta deportiva)\\b" +
  ".{0,65}\\b(?:para mi|por mi|para una boda|por internet|hoy|manana|este fin de semana|en una tienda|en linea)\\b" +
  "|\\b(?:recomienda(?:me)?|sugiere(?:me)?|elige(?:me)?|escoge(?:me)?|busca(?:me)?)\\b.{0,45}\\b(?:hotel|marca de zapatos|marca de zapatillas)\\b" +
  ".{0,70}\\b(?:comprar|reservar|para una boda|este fin de semana|hoy)\\b");
 private static final Pattern EXERCISE_FRAME = Pattern.compile(
  "\\b(?:en|para) (?:un|una|el|la) (?:ejercicio|problema|tarea|actividad) (?:de|sobre)\\b");
 private final JdbcTemplate db;private final IdentityService identities;private final OpenAiGateway provider;private final TransactionTemplate tx;
 @Value("${main.ai.supervised-demo:false}") private boolean supervisedDemo;
 @Value("${main.ai.demo-users:}") private String demoUsers="";
 public AssistantService(JdbcTemplate db,IdentityService identities,OpenAiGateway provider,PlatformTransactionManager tm){this.db=db;this.identities=identities;this.provider=provider;this.tx=new TransactionTemplate(tm);}
 public record Input(String clientKey,String question){}
 public record Reply(String clientKey,String answer,String model){}
 public Reply ask(String actor,Input input){
  requireSchoolAccount(actor);
  String question=IdentityService.text(input.question(),2000,"consulta");
  if(restricted(question))throw new DomainException(HttpStatus.BAD_REQUEST,"AI_QUERY_RESTRICTED",
   "El asistente solo responde consultas educativas generales. Retira los datos personales o reformula tu pregunta.");
  try{UUID.fromString(input.clientKey());}catch(Exception e){throw DomainException.invalid("clientKey UUID requerido.");}
  // Reject cached answers generated before the current educational scope checks.
  String hash;try{hash=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(("educational-v2\n"+question).getBytes(StandardCharsets.UTF_8)));}catch(Exception e){throw new IllegalStateException(e);}
  String cached=tx.execute(status->{
   db.queryForObject("SELECT username FROM main_user WHERE username=? FOR UPDATE",String.class,actor);
   db.update("DELETE FROM assistant_request WHERE username=? AND created_at<?",actor,java.sql.Timestamp.from(java.time.Instant.now().minusSeconds(86400)));
   var previous=db.queryForList("SELECT * FROM assistant_request WHERE username=? AND client_key=?",actor,input.clientKey());
   if(!previous.isEmpty()){
    var row=previous.getFirst();
    if(!hash.equals(row.get("QUESTION_HASH"))&&!hash.equals(row.get("question_hash")))throw conflict("La clave pertenece a otra consulta.");
    String state=Objects.toString(row.getOrDefault("STATE",row.get("state")));
    if(state.equals("COMPLETED"))return Objects.toString(row.getOrDefault("ANSWER",row.get("answer")));
    throw conflict("La consulta ya fue procesada o sigue en curso. Para una consulta nueva usa otra clave.");
   }
   Long used=db.queryForObject("SELECT COUNT(*) FROM assistant_request WHERE username=? AND created_at>=?",Long.class,actor,java.sql.Timestamp.from(java.time.Instant.now().minusSeconds(86400)));
   if(used>=20)throw new DomainException(HttpStatus.TOO_MANY_REQUESTS,"AI_DAILY_LIMIT","Límite: 20 consultas por cuenta en 24 horas.");
   db.update("INSERT INTO assistant_request(username,client_key,question_hash,state) VALUES(?,?,?,'PENDING')",actor,input.clientKey(),hash);return null;
  });
  if(cached!=null)return new Reply(input.clientKey(),cached,provider.model());
  try{
   String answer=personalAction(question)?EDUCATIONAL_SCOPE_MESSAGE:answer(question);
   requireSchoolAccount(actor);
   if(restricted(answer))throw new DomainException(HttpStatus.UNPROCESSABLE_ENTITY,"AI_RESPONSE_RESTRICTED",
    "La respuesta no se puede mostrar. Reformula la consulta como una pregunta educativa general.");
   if(personalAction(answer))answer=EDUCATIONAL_SCOPE_MESSAGE;
   db.update("UPDATE assistant_request SET state='COMPLETED',answer=? WHERE username=? AND client_key=?",answer,actor,input.clientKey());
   return new Reply(input.clientKey(),answer,provider.model());
  }catch(RuntimeException ex){db.update("UPDATE assistant_request SET state='FAILED' WHERE username=? AND client_key=?",actor,input.clientKey());throw ex;}
 }
 private String answer(String question){
  if(!provider.usesOllama())return provider.answer(question);
  return db.execute((ConnectionCallback<String>) connection->{
   String engine=connection.getMetaData().getDatabaseProductName();
   if(!"MySQL".equalsIgnoreCase(engine)&&!"MariaDB".equalsIgnoreCase(engine))
    return provider.answer(question);
   try(var lock=connection.prepareStatement("SELECT GET_LOCK(?,0)")){
    lock.setString(1,INFERENCE_LOCK);
    try(var result=lock.executeQuery()){
     if(!result.next()||result.getObject(1)==null)
      throw new DomainException(HttpStatus.SERVICE_UNAVAILABLE,"AI_PROVIDER_UNAVAILABLE","El asistente no está disponible.");
     if(result.getInt(1)!=1)throw new DomainException(HttpStatus.TOO_MANY_REQUESTS,"AI_BUSY","El asistente está atendiendo otra consulta. Intenta en unos momentos.");
    }
   }
   try{
    return provider.answer(question);
   }finally{
    try(var release=connection.prepareStatement("SELECT RELEASE_LOCK(?)")){
     release.setString(1,INFERENCE_LOCK);
     release.executeQuery().close();
    }catch(java.sql.SQLException error){
     connection.abort(Runnable::run);
     throw error;
    }
   }
  });
 }
 private void requireSchoolAccount(String actor){
  if(!Set.of("ALUMNO","DOCENTE","FAMILIAR").contains(identities.active(actor).role()))throw DomainException.denied();
  if(supervisedDemo&&Arrays.stream(demoUsers.split(",")).map(String::strip).noneMatch(actor::equals)){
   throw new DomainException(HttpStatus.FORBIDDEN,"AI_DEMO_ONLY","El asistente está disponible solo para cuentas ficticias de la demostración supervisada.");
  }
 }
 private static boolean restricted(String text){
  String normalized=normalized(text);
  return PRIVATE_DATA.matcher(normalized).find()||RESTRICTED_CONTENT.matcher(normalized).find();
 }
 private static boolean personalAction(String text){
  String normalized=normalized(text);
  return PERSONAL_ACTION.matcher(normalized).find()&&!EXERCISE_FRAME.matcher(normalized).find();
 }
 private static String normalized(String text){
  return Normalizer.normalize(text,Normalizer.Form.NFKD).toLowerCase(Locale.ROOT)
   .replaceAll("[\\p{M}\\p{Cf}]","").replaceAll("\\s+"," ");
 }
 private static DomainException conflict(String message){return new DomainException(HttpStatus.CONFLICT,"AI_REQUEST_EXISTS",message);}
}
