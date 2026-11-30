package pe.tecsup.main.community;
import java.math.BigDecimal;
import java.sql.Timestamp;
import java.time.*;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeFormatterBuilder;
import java.time.temporal.ChronoField;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
@Service
public class GradeService {
 static final long MAX_VERSION=9007199254740991L;
 private static final DateTimeFormatter RECORDED_AT=new DateTimeFormatterBuilder()
  .appendPattern("uuuu-MM-dd HH:mm:ss").appendFraction(ChronoField.NANO_OF_SECOND,1,9,true)
  .toFormatter(Locale.ROOT).withZone(ZoneId.of("America/Lima"));
 private final JdbcTemplate db;private final IdentityService users;private final AcademicService academic;private final Clock clock;private final AdministrativeAudit audit;
 public GradeService(JdbcTemplate db,IdentityService users,AcademicService academic,Clock clock,AdministrativeAudit audit){this.db=db;this.users=users;this.academic=academic;this.clock=clock;this.audit=audit;}
 public record Grade(String id,String assessment,BigDecimal score,BigDecimal maximum,String recordedAt,long version){}
 public record CourseGrades(long courseId,String course,String teacher,List<Grade> grades){}
 public record Input(long studentId,String assessment,BigDecimal score,BigDecimal maximum,Long expectedVersion){}
 static String formatRecordedAt(Timestamp timestamp){return RECORDED_AT.format(timestamp.toInstant());}
 private Grade map(java.sql.ResultSet row,int index)throws java.sql.SQLException{
  return new Grade(row.getString(1),row.getString(2),row.getBigDecimal(3),row.getBigDecimal(4),formatRecordedAt(row.getTimestamp(5)),row.getLong(6));
 }
 static DomainException conflict(){
  return new DomainException(HttpStatus.CONFLICT,"CONFLICT","La nota cambió. Actualiza el curso antes de guardarla.");
 }
 public List<CourseGrades> own(String actor){
  var user=users.active(actor);if(!user.role().equals("ALUMNO"))throw DomainException.denied();
  return academic.agenda(actor).courses().stream().map(c->new CourseGrades(c.id(),c.name(),c.teacher(),
   db.query("SELECT id,assessment,score,maximum,recorded_at,version FROM course_grade WHERE course_id=? AND student_id=? ORDER BY recorded_at,id",
    this::map,c.id(),user.alumnoId()))).toList();
 }
 public record StudentGrades(long studentId,String name,List<Grade> grades){}
 public List<StudentGrades> roster(String actor,long course){
  var user=users.active(actor);
  var teacher=db.queryForList("SELECT docente_id FROM curso WHERE id=?",Long.class,course);
  if(teacher.isEmpty())throw DomainException.missing();
  if(!user.role().equals("DOCENTE")||!Objects.equals(user.docenteId(),teacher.getFirst()))throw DomainException.denied();
  return db.query("SELECT a.id,a.nombre FROM alumno a JOIN matricula m ON m.alumno_id=a.id WHERE m.curso_id=? ORDER BY a.nombre,a.id",
   (r,n)->new StudentGrades(r.getLong(1),r.getString(2),db.query("SELECT id,assessment,score,maximum,recorded_at,version FROM course_grade WHERE course_id=? AND student_id=? ORDER BY assessment,id",
    this::map,course,r.getLong(1))),course);
 }
 @Transactional public Grade save(String actor,long course,Input input){
  var user=users.active(actor);
  var teacher=db.queryForList("SELECT docente_id FROM curso WHERE id=? FOR UPDATE",Long.class,course);
  if(teacher.isEmpty())throw DomainException.missing();
  if(!user.role().equals("ADMIN")&&!(user.role().equals("DOCENTE")&&Objects.equals(user.docenteId(),teacher.getFirst())))throw DomainException.denied();
  if(db.queryForObject("SELECT COUNT(*) FROM matricula WHERE curso_id=? AND alumno_id=?",Long.class,course,input.studentId())==0)throw DomainException.missing();
  String assessment=IdentityService.text(input.assessment(),120,"evaluación");
  var score=input.score();var maximum=input.maximum();
  if(score==null||maximum==null||maximum.signum()<=0||maximum.compareTo(new BigDecimal("1000"))>0||score.signum()<0||score.compareTo(maximum)>0||score.stripTrailingZeros().scale()>2||maximum.stripTrailingZeros().scale()>2)
   throw DomainException.invalid("Nota entre 0 y la escala máxima (hasta 1000), con máximo dos decimales.");
  var previous=db.queryForList("SELECT id FROM course_grade WHERE course_id=? AND student_id=? AND assessment=? FOR UPDATE",String.class,course,input.studentId(),assessment);
  if(!previous.isEmpty()&&!db.queryForList("SELECT id FROM school_mark WHERE id=? FOR UPDATE",String.class,previous.getFirst()).isEmpty())
   throw new DomainException(HttpStatus.CONFLICT,"CONFLICT","Esta nota pertenece a una evaluación escolar. Edítala en Evaluación escolar para conservar su competencia y periodo.");
  Long version=input.expectedVersion();
  if(version==null)throw new DomainException(HttpStatus.CONFLICT,"VERSION_REQUIRED","Actualiza la aplicación o recarga el portal antes de editar notas.");
  if(version < -1 || version > MAX_VERSION)throw DomainException.invalid("Indica una revisión entera válida.");
  if(previous.isEmpty()!=(version==-1)||version==MAX_VERSION)throw conflict();
  String id=previous.isEmpty()?UUID.randomUUID().toString():previous.getFirst();
  Instant instant=clock.instant();
  var now=Timestamp.from(instant);
  if(previous.isEmpty())db.update("INSERT INTO course_grade(id,course_id,student_id,assessment,score,maximum,recorded_by,recorded_at,version) VALUES(?,?,?,?,?,?,?,?,0)",id,course,input.studentId(),assessment,score,maximum,actor,now);
  else if(db.update("UPDATE course_grade SET score=?,maximum=?,recorded_by=?,recorded_at=?,version=version+1 WHERE id=? AND version=?",score,maximum,actor,now,id,version)!=1)throw conflict();
  audit.recordAt(actor,previous.isEmpty()?"GRADE_CREATED":"GRADE_UPDATED",id,instant);
  var saved=db.queryForObject("SELECT id,assessment,score,maximum,recorded_at,version FROM course_grade WHERE id=? FOR UPDATE",this::map,id);
  return new Grade(id,assessment,score,maximum,saved.recordedAt(),saved.version());
 }
}
