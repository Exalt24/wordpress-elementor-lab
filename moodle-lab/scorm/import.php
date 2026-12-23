<?php
// Adds the package as a SCORM activity through the same function the "Add an activity" form calls, then prints ids as one JSON line.
//   php import.php <courseid> <zip path inside the container>      |   php import.php grade <cmid> <username>
define('CLI_SCRIPT', true);
foreach (['/bitnami/moodle/config.php', '/opt/bitnami/moodle/config.php'] as $c) {
    if (is_file($c)) { require($c); break; }
}
require_once($CFG->dirroot . '/course/modlib.php');
require_once($CFG->dirroot . '/mod/scorm/lib.php');
require_once($CFG->dirroot . '/mod/scorm/locallib.php');
require_once($CFG->libdir . '/gradelib.php');
\core\session\manager::set_user(get_admin());

if ($argv[1] === 'grade') {
    $cm = get_coursemodule_from_id('scorm', (int)$argv[2], 0, false, MUST_EXIST);
    $user = $DB->get_record('user', ['username' => $argv[3]], '*', MUST_EXIST);
    $grades = grade_get_grades($cm->course, 'mod', 'scorm', $cm->instance, $user->id);
    $grade = $grades->items[0]->grades[$user->id]->grade ?? null;
    echo json_encode(['grade' => $grade === null ? null : (float)$grade]), "\n";
    exit;
}

$course = get_course((int)$argv[1]);
$draft = file_get_unused_draft_itemid();
get_file_storage()->create_file_from_pathname(['contextid' => context_user::instance($USER->id)->id, 'component' => 'user',
    'filearea' => 'draft', 'itemid' => $draft, 'filepath' => '/', 'filename' => basename($argv[2])], $argv[2]);
$info = (object)(array)get_config('scorm');
$info->modulename = 'scorm';
$info->module = $DB->get_field('modules', 'id', ['name' => 'scorm'], MUST_EXIST);
$info->course = $course->id;
$info->section = 1;
$info->visible = 1;
$info->name = 'Turn a recorded walkthrough into an SOP';
$info->intro = 'Three short lessons and a five question check. The pass mark is 80.';
$info->introformat = FORMAT_HTML;
$info->scormtype = SCORM_TYPE_LOCAL;
$info->packagefile = $draft;
$info->grademethod = 1;      // highest score
$info->maxgrade = 100;
$info->maxattempt = 0;
$info->width = 100;
$info->height = 600;
$info->popup = 0;
$info->skipview = 0;
$info->timeopen = 0;
$info->timeclose = 0;
$info->cmidnumber = '';
$created = add_moduleinfo($info, $course);
$scos = $DB->count_records('scorm_scoes', ['scorm' => $created->instance, 'scormtype' => 'sco']);
echo json_encode(['cmid' => (int)$created->coursemodule, 'scos' => $scos, 'version' => $DB->get_field('scorm', 'version', ['id' => $created->instance])]), "\n";
