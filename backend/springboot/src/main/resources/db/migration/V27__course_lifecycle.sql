-- Defaults preserve existing courses as active and protect unverified history.
ALTER TABLE curso ADD COLUMN archived BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE curso ADD COLUMN history_verified_empty BOOLEAN NOT NULL DEFAULT FALSE;

-- Grades and publications already have indexes that lead with course_id.
CREATE INDEX idx_school_course_course ON school_course (course_id);
ALTER TABLE school_course
    ADD CONSTRAINT fk_school_course_course FOREIGN KEY (course_id) REFERENCES curso (id) ON DELETE RESTRICT;
ALTER TABLE course_grade
    ADD CONSTRAINT fk_course_grade_course FOREIGN KEY (course_id) REFERENCES curso (id) ON DELETE RESTRICT;
ALTER TABLE school_publication
    ADD CONSTRAINT fk_school_publication_course FOREIGN KEY (course_id) REFERENCES curso (id) ON DELETE RESTRICT;

-- Keep evidence of academic use even after a linked record is removed.
-- Executable MySQL comments leave the portable schema usable in H2.
/*!80000 CREATE TRIGGER course_history_assignment_insert BEFORE INSERT ON school_course
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.course_id AND history_verified_empty=TRUE */;
/*!80000 CREATE TRIGGER course_history_enrollment_insert BEFORE INSERT ON matricula
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.curso_id AND history_verified_empty=TRUE */;
/*!80000 CREATE TRIGGER course_history_activity_insert BEFORE INSERT ON actividad
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.curso_id AND history_verified_empty=TRUE */;
/*!80000 CREATE TRIGGER course_history_schedule_insert BEFORE INSERT ON timetable
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.curso_id AND history_verified_empty=TRUE */;
/*!80000 CREATE TRIGGER course_history_grade_insert BEFORE INSERT ON course_grade
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.course_id AND history_verified_empty=TRUE */;
/*!80000 CREATE TRIGGER course_history_publication_insert BEFORE INSERT ON school_publication
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.course_id AND history_verified_empty=TRUE */;

/*!80000 CREATE TRIGGER course_history_assignment_update BEFORE UPDATE ON school_course
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.course_id AND OLD.course_id<>NEW.course_id AND history_verified_empty=TRUE */;
/*!80000 CREATE TRIGGER course_history_enrollment_update BEFORE UPDATE ON matricula
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.curso_id AND OLD.curso_id<>NEW.curso_id AND history_verified_empty=TRUE */;
/*!80000 CREATE TRIGGER course_history_activity_update BEFORE UPDATE ON actividad
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.curso_id AND OLD.curso_id<>NEW.curso_id AND history_verified_empty=TRUE */;
/*!80000 CREATE TRIGGER course_history_schedule_update BEFORE UPDATE ON timetable
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.curso_id AND OLD.curso_id<>NEW.curso_id AND history_verified_empty=TRUE */;
/*!80000 CREATE TRIGGER course_history_grade_update BEFORE UPDATE ON course_grade
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.course_id AND OLD.course_id<>NEW.course_id AND history_verified_empty=TRUE */;
/*!80000 CREATE TRIGGER course_history_publication_update BEFORE UPDATE ON school_publication
    FOR EACH ROW UPDATE curso SET history_verified_empty=FALSE WHERE id=NEW.course_id AND OLD.course_id<>NEW.course_id AND history_verified_empty=TRUE */;
