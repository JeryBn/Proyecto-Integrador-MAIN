package pe.tecsup.main.community;
import java.math.BigDecimal;
import java.sql.Timestamp;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.transaction.annotation.Transactional;
import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;
@org.springframework.context.annotation.Import(pe.tecsup.main.AdminTestFixture.class)
@SpringBootTest(properties={"spring.datasource.url=jdbc:h2:mem:grades_test;DB_CLOSE_DELAY=-1","test.admin.username=admin_grades","test.admin.password=SyntheticGrades2026!"})
@AutoConfigureMockMvc @Transactional
class GradeIntegrationTest{
 @Autowired GradeService grades;@Autowired IdentityService users;@Autowired MockMvc mvc;
 @Autowired JdbcTemplate db;@Autowired AcademicService academic;@Autowired AdministrativeAudit audit;
 GradeService.Input input(long student,String label,String score,String maximum){return new GradeService.Input(student,label,new BigDecimal(score),new BigDecimal(maximum),-1L);}
 @BeforeEach void setup(){users.create("admin_grades",new IdentityService.NewAccount("teacher_grades","Profesor","DOCENTE","SyntheticTeacher2026!",null,1L));}
 @Test void eachStudentSeesOnlyOwnGradesAndEnrollment(){
  grades.save("teacher_grades",1,input(1,"Examen","16","20"));
  grades.save("admin_grades",3,input(2,"Privado","9","10"));
  assertEquals(2,grades.own("alumno").size());assertEquals("16.00",grades.own("alumno").getFirst().grades().isEmpty()?grades.own("alumno").getLast().grades().getFirst().score().toPlainString():grades.own("alumno").getFirst().grades().getFirst().score().toPlainString());
  assertEquals(1,grades.own("otro").size());assertEquals("Privado",grades.own("otro").getFirst().grades().getFirst().assessment());
  assertTrue(grades.own("vacio").isEmpty());
 }
 @Test void studentsCannotWriteAndTeachersCannotGradeOtherCourses(){
  assertThrows(DomainException.class,()->grades.save("alumno",1,input(1,"Examen","16","20")));
  assertThrows(DomainException.class,()->grades.save("teacher_grades",3,input(2,"Examen","16","20")));
  assertThrows(DomainException.class,()->grades.save("teacher_grades",1,input(2,"No matriculado","16","20")));
  assertThrows(DomainException.class,()->grades.own("teacher_grades"));
 }
 @Test void scaleAndCorrectionAreExplicitWithoutInventedAverage(){
  var first=grades.save("teacher_grades",1,input(1,"Práctica","0","10"));
  var corrected=grades.save("teacher_grades",1,new GradeService.Input(1,"Práctica",new BigDecimal("8.5"),BigDecimal.TEN,first.version()));
  assertEquals(first.id(),corrected.id());assertEquals(new BigDecimal("8.5"),corrected.score());
  for(String score:new String[]{"-1","21","1.234"})assertThrows(DomainException.class,()->grades.save("teacher_grades",1,input(1,"Error",score,"20")));
  assertThrows(DomainException.class,()->grades.save("teacher_grades",1,input(1,"Error","0","0")));
 }
 @Test void rosterIsRestrictedToAssignedTeacherAndIncludesSavedCorrections(){
  assertEquals(1,grades.roster("teacher_grades",1).size());
  assertEquals(1,grades.roster("teacher_grades",1).getFirst().studentId());
  assertThrows(DomainException.class,()->grades.roster("alumno",1));
  assertThrows(DomainException.class,()->grades.roster("teacher_grades",3));
  grades.save("teacher_grades",1,input(1,"Control docente","15.5","20"));
  assertEquals("15.50",grades.roster("teacher_grades",1).getFirst().grades().getFirst().score().toPlainString());
 }
 @Test void staleAndroidEditsAndDuplicateCreationAreRejected(){
  grades.save("teacher_grades",1,new GradeService.Input(1,"Control simultáneo",new BigDecimal("10"),new BigDecimal("20"),-1L));
  assertThrows(DomainException.class,()->grades.save("teacher_grades",1,new GradeService.Input(1,"Control simultáneo",new BigDecimal("11"),new BigDecimal("20"),-1L)));
  var old=grades.roster("teacher_grades",1).getFirst().grades().getFirst();
  grades.save("teacher_grades",1,new GradeService.Input(1,"Control simultáneo",new BigDecimal("12"),new BigDecimal("20"),old.version()));
  assertThrows(DomainException.class,()->grades.save("teacher_grades",1,new GradeService.Input(1,"Control simultáneo",new BigDecimal("13"),new BigDecimal("20"),old.version())));
  assertEquals(new BigDecimal("12.00"),grades.roster("teacher_grades",1).getFirst().grades().getFirst().score());
 }
 @Test void csrfAndAnonymousAccessAreDenied()throws Exception{
  mvc.perform(get("/api/v1/grades")).andExpect(status().isUnauthorized());
  mvc.perform(put("/api/v1/teaching/courses/1/grades").with(user("teacher_grades").roles("DOCENTE")).contentType("application/json").content("{}")).andExpect(status().isForbidden());
  mvc.perform(get("/api/v1/grades").with(user("alumno").roles("ALUMNO"))).andExpect(status().isOk()).andExpect(jsonPath("$[0].course").exists());
 }
 @Test void returnedVersionUsesDatabasePrecisionAndPreservesCreationAfterEdit(){
  var firstAt=Instant.parse("2027-01-01T04:59:59.123456789Z");
  var created=gradeServiceAt(firstAt).save("teacher_grades",1,new GradeService.Input(1,"Cruce de año",BigDecimal.TEN,new BigDecimal("20"),-1L));
  assertEquals("2026-12-31 23:59:59.123457",created.recordedAt());
  assertEquals(created.recordedAt(),grades.roster("teacher_grades",1).getFirst().grades().getFirst().recordedAt());
  var creation=auditTime(created.id(),"GRADE_CREATED");
  assertEquals(Instant.parse("2027-01-01T04:59:59.123457Z"),creation);

  var nextAt=Instant.parse("2027-01-01T05:00:00.234567891Z");
  var editor=gradeServiceAt(nextAt);
  var update=new GradeService.Input(1,"Cruce de año",new BigDecimal("16"),new BigDecimal("20"),created.version());
  var edited=editor.save("teacher_grades",1,update);
  assertEquals(created.id(),edited.id());
  assertEquals("2027-01-01 00:00:00.234568",edited.recordedAt());
  assertEquals(edited.recordedAt(),grades.roster("teacher_grades",1).getFirst().grades().getFirst().recordedAt());
  assertEquals(creation,auditTime(created.id(),"GRADE_CREATED"));
  assertEquals(Instant.parse("2027-01-01T05:00:00.234568Z"),auditTime(created.id(),"GRADE_UPDATED"));
  assertThrows(DomainException.class,()->editor.save("teacher_grades",1,update));
 }
 private GradeService gradeServiceAt(Instant instant){
  return new GradeService(db,users,academic,Clock.fixed(instant,ZoneOffset.UTC),audit);
 }
 @Test void sameInstantKeepsOneWinnerAndRejectsInvalidOrMissingRevisions()throws Exception{
  var fixed=gradeServiceAt(Instant.parse("2027-01-01T05:00:00Z"));
  var created=fixed.save("teacher_grades",1,input(1,"Misma hora","10","20"));
  var next=new GradeService.Input(1,"Misma hora",new BigDecimal("13"),new BigDecimal("20"),0L);
  var edited=fixed.save("teacher_grades",1,next);
  assertEquals(created.recordedAt(),edited.recordedAt());
  assertEquals(1L,edited.version());
  assertEquals("CONFLICT",assertThrows(DomainException.class,()->fixed.save("teacher_grades",1,next)).code);
  assertEquals(1,db.queryForObject("SELECT COUNT(*) FROM administrative_audit WHERE subject=? AND action='GRADE_UPDATED'",Integer.class,created.id()));
  String path="/api/v1/teaching/courses/1/grades";
  String body="{\"studentId\":1,\"assessment\":\"Misma hora\",\"score\":19,\"maximum\":20";
  mvc.perform(put(path).with(user("teacher_grades").roles("DOCENTE")).with(csrf()).contentType("application/json").content(body+"}"))
   .andExpect(status().isConflict()).andExpect(jsonPath("$.error.code").value("VERSION_REQUIRED"));
  for(String bad:new String[]{"1.0","true","\"1\"","9007199254740992","-2"})
   mvc.perform(put(path).with(user("teacher_grades").roles("DOCENTE")).with(csrf()).contentType("application/json").content(body+",\"expectedVersion\":"+bad+"}"))
    .andExpect(status().isBadRequest());
 }
 private Instant auditTime(String id,String action){
  return db.queryForObject("SELECT occurred_at FROM administrative_audit WHERE subject=? AND action=?",Timestamp.class,id,action).toInstant();
 }
}
