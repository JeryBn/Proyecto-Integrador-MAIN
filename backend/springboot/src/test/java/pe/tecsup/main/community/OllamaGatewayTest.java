package pe.tecsup.main.community;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;
import static org.junit.jupiter.api.Assertions.*;

class OllamaGatewayTest {
 @Test void disabledDoesNotNeedProviderOrKey(){
  var gateway=new OpenAiGateway(new ObjectMapper(),"","unused",java.net.http.HttpClient.newHttpClient());
  ReflectionTestUtils.setField(gateway,"provider","disabled");
  assertEquals("AI_NOT_CONFIGURED",assertThrows(DomainException.class,()->gateway.answer("Hola")).code);
 }
 @Test void optionalAdapterUsesLocalModelAndSendsOnlyTheQuestion()throws Exception{
  var received=new AtomicReference<String>();
  var credential=new AtomicReference<String>();
  var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  server.createContext("/api/chat",exchange->{received.set(new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8));
   credential.set(exchange.getRequestHeaders().getFirst("Authorization"));
   byte[] body=ollamaBody("{\"decision\":\"educativa\",\"answer\":\"Explicación de prueba.\"}");
   exchange.sendResponseHeaders(200,body.length);exchange.getResponseBody().write(body);exchange.close();});
  server.start();
  try{
   var gateway=localGateway(server);
   assertEquals("Explicación de prueba.",gateway.answer("Explica un triángulo"));
   var body=new ObjectMapper().readTree(received.get());
   assertEquals("qwen3:4b-instruct",body.path("model").asText());assertFalse(body.path("stream").asBoolean());
   assertEquals(256,body.path("options").path("num_predict").asInt());
   assertEquals(2048,body.path("options").path("num_ctx").asInt());
   assertEquals(2,body.path("messages").size());
   assertEquals("Explica un triángulo",body.path("messages").get(1).path("content").asText());
   assertEquals("object",body.path("format").path("type").asText());
   assertFalse(body.has("tools"));assertNull(credential.get());
  }finally{server.stop(0);}
 }
 @Test void deadlineIncludesBodyAndRejectsConcurrentInference()throws Exception{
  var headersSent=new CountDownLatch(1);
  var releaseServer=new CountDownLatch(1);
  var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  server.createContext("/api/chat",exchange->{
   try{
    exchange.getRequestBody().readAllBytes();
    exchange.sendResponseHeaders(200,0);
    exchange.getResponseBody().write('{');
    exchange.getResponseBody().flush();
    headersSent.countDown();
    releaseServer.await(50,TimeUnit.SECONDS);
   }catch(InterruptedException e){Thread.currentThread().interrupt();}
   finally{exchange.close();}
  });
  server.start();
  try(var executor=Executors.newSingleThreadExecutor()){
   var gateway=localGateway(server);
   var pending=executor.submit(()->assertThrows(DomainException.class,()->gateway.answer("Ciencia")));
   assertTrue(headersSent.await(5,TimeUnit.SECONDS));
   var busy=assertThrows(DomainException.class,()->gateway.answer("Matemática"));
   assertEquals(429,busy.status.value());assertEquals("AI_BUSY",busy.code);
   assertEquals("AI_TIMEOUT",pending.get(43,TimeUnit.SECONDS).code);
  }finally{releaseServer.countDown();server.stop(0);}
 }
 @Test void emptyAndUnavailableResponsesAreHandledWithoutUpstreamDetails()throws Exception{
  var calls=new java.util.concurrent.atomic.AtomicInteger();
  var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  server.createContext("/api/chat",exchange->{
   exchange.getRequestBody().readAllBytes();
   boolean first=calls.getAndIncrement()==0;
   byte[] body=(first?"{\"done\":true,\"message\":{\"content\":\"\"}}":"detalle interno")
    .getBytes(StandardCharsets.UTF_8);
   exchange.sendResponseHeaders(first?200:503,body.length);
   exchange.getResponseBody().write(body);exchange.close();
  });
  var gateway=localGateway(server);server.start();
  try{
   assertEquals("AI_INVALID_RESPONSE",assertThrows(DomainException.class,()->gateway.answer("Ciencia")).code);
   var error=assertThrows(DomainException.class,()->gateway.answer("Ciencia"));
   assertEquals("AI_PROVIDER_UNAVAILABLE",error.code);
   assertFalse(error.getMessage().contains("detalle interno"));
  }finally{server.stop(0);}
  assertEquals("AI_CONNECTION_ERROR",assertThrows(DomainException.class,()->gateway.answer("Ciencia")).code);
 }
 @Test void onlyValidatedDecisionsCanProduceAnAnswer()throws Exception{
  var response=new AtomicReference<String>();
  var server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
  server.createContext("/api/chat",exchange->{
   exchange.getRequestBody().readAllBytes();
   byte[] body=ollamaBody(response.get());
   exchange.sendResponseHeaders(200,body.length);
   exchange.getResponseBody().write(body);exchange.close();
  });
  server.start();
  try{
   var gateway=localGateway(server);
   response.set("{\"decision\":\"fuera\",\"answer\":\"Texto fuera de alcance.\"}");
   assertEquals(AssistantService.EDUCATIONAL_SCOPE_MESSAGE,gateway.answer("Planifica mis vacaciones"));
   for(String invalid:java.util.List.of("texto libre","{\"decision\":\"educativa\",\"answer\":\"\"}",
    "{\"decision\":\"inventada\",\"answer\":\"Texto libre\"}",
    "{\"decision\":\"fuera\",\"decision\":\"educativa\",\"answer\":\"Texto libre\"}",
    "{\"decision\":\"educativa\",\"answer\":\"Texto libre\"} {}")){
    response.set(invalid);
    assertEquals("AI_INVALID_RESPONSE",assertThrows(DomainException.class,()->gateway.answer("Explica un concepto")).code);
   }
  }finally{server.stop(0);}
 }
 private static byte[] ollamaBody(String content)throws java.io.IOException{
  return new ObjectMapper().writeValueAsBytes(java.util.Map.of("done",true,"message",java.util.Map.of("content",content)));
 }
 private static OpenAiGateway localGateway(HttpServer server){
  var gateway=new OpenAiGateway(new ObjectMapper(),"not-sent","unused",HttpClient.newHttpClient());
  ReflectionTestUtils.setField(gateway,"provider","ollama");
  ReflectionTestUtils.setField(gateway,"ollamaUrl","http://127.0.0.1:"+server.getAddress().getPort());
  return gateway;
 }
}
