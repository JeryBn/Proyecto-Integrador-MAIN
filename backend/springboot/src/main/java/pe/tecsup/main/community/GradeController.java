package pe.tecsup.main.community;
import com.fasterxml.jackson.databind.JsonNode;
import java.math.BigDecimal;
import java.security.Principal;
import java.util.*;
import org.springframework.web.bind.annotation.*;
@RestController
public class GradeController {
 private final GradeService grades;
 public GradeController(GradeService grades){this.grades=grades;}
 @GetMapping("/api/v1/grades") public List<GradeService.CourseGrades> own(Principal p){return grades.own(p.getName());}
 @GetMapping("/api/v1/teaching/courses/{courseId}/grades") public List<GradeService.StudentGrades> roster(Principal p,@PathVariable long courseId){return grades.roster(p.getName(),courseId);}
 @PutMapping({"/api/v1/teaching/courses/{courseId}/grades","/api/admin/v1/courses/{courseId}/grades"})
 public GradeService.Grade save(Principal p,@PathVariable long courseId,@RequestBody WriteGrade input){
  JsonNode version=input.expectedVersion();
  if(version!=null&&!version.isNull()&&(!version.isIntegralNumber()||!version.canConvertToLong()))
   throw DomainException.invalid("Indica una revisión entera válida.");
  Long expected=version==null||version.isNull()?null:version.longValue();
  return grades.save(p.getName(),courseId,new GradeService.Input(input.studentId(),input.assessment(),input.score(),input.maximum(),expected));
 }
 public record WriteGrade(long studentId,String assessment,BigDecimal score,BigDecimal maximum,JsonNode expectedVersion,String expectedRecordedAt){}
}
