<?php
// Runs the team filter outside WordPress with the few WordPress functions it calls replaced by plain stand-ins.
// docker run --rm -v <news-lab>:/lab wordpress:cli php /lab/tests/php_filter_test.php

$GLOBALS['options'] = [];
$GLOBALS['filters'] = [];
$GLOBALS['posts'] = [];
$GLOBALS['deleted'] = [];

function get_option($name, $default = false) { return $GLOBALS['options'][$name] ?? $default; }
function add_filter($hook, $fn, $priority = 10, $args = 1) { $GLOBALS['filters'][$hook][] = $fn; }
function get_posts($args) { return array_keys($GLOBALS['posts']); }
function get_post($id) { return (object) $GLOBALS['posts'][$id]; }
function wp_delete_post($id, $force) { $GLOBALS['deleted'][] = $id; unset($GLOBALS['posts'][$id]); }

require '/lab/mu-plugins/lab-team-filter.php';

class Item
{
    public function __construct(private ?string $title, private ?string $excerpt) {}
    public function getTitle(): ?string { return $this->title; }
    public function getExcerpt(): ?string { return $this->excerpt; }
}

$fails = [];
function check($name, $ok) { global $fails; if (!$ok) { $fails[] = $name; } }
function filter_item($item) { return ($GLOBALS['filters']['wpra.importer.item.filter'][0])($item, null); }

// no keywords: nothing is filtered, which is how the lab reproduces the problem
$GLOBALS['options']['lab_team_keywords'] = '';
check('empty option keeps everything', filter_item(new Item('Condo prices rise', 'x')) !== null);
check('empty keyword list is empty', lab_team_keywords() === []);

$GLOBALS['options']['lab_team_keywords'] = ' Aviation Team , jets ,';
check('keywords are trimmed and lower cased and blanks dropped', lab_team_keywords() === ['aviation team', 'jets']);

$team = new Item('Aviation team signs two rookies', 'Both report next week.');
$condo = new Item('Condo prices rise again', 'Listings in the harbor district rose.');
check('a team title is kept', filter_item($team) === $team);
check('an unrelated item is dropped', filter_item($condo) === null);
check('matching ignores case', filter_item(new Item('AVIATION TEAM wins', '')) !== null);
check('a keyword only in the excerpt keeps the item', filter_item(new Item('Weekend roundup', 'the aviation team won')) !== null);
check('a second keyword also keeps an item', filter_item(new Item('Jets extend coach', '')) !== null);
check('an item with no title and no excerpt is dropped', filter_item(new Item(null, null)) === null);
check('an item already dropped stays dropped', ($GLOBALS['filters']['wpra.importer.item.filter'][0])(null, null) === null);
check('a keyword inside another word still matches (substring rule is the documented one)', lab_is_team_text('the aviationteam', ['aviation']) === true);
check('no text and one keyword is not a match', lab_is_team_text('', ['aviation']) === false);

// pruning deletes only the stored items that do not match and reports how many
$GLOBALS['posts'] = [
    1 => ['post_title' => 'Aviation team gives an injury update', 'post_content' => '', 'post_excerpt' => ''],
    2 => ['post_title' => 'Open house on Lakeview Drive', 'post_content' => 'three open houses', 'post_excerpt' => ''],
    3 => ['post_title' => 'Tigers edge Eastside', 'post_content' => '', 'post_excerpt' => ''],
    4 => ['post_title' => 'Weekend roundup', 'post_content' => 'with a note about the aviation team', 'post_excerpt' => ''],
];
$removed = lab_prune_off_topic();
check('prune returns the number removed', $removed === 2);
check('prune deleted the right posts', $GLOBALS['deleted'] === [2, 3]);
check('prune kept the team posts', array_keys($GLOBALS['posts']) === [1, 4]);

$GLOBALS['options']['lab_team_keywords'] = '';
$GLOBALS['deleted'] = [];
check('prune with no keywords removes nothing', lab_prune_off_topic() === 0 && $GLOBALS['deleted'] === []);

if ($fails) {
    echo "FAILED: " . implode(' | ', $fails) . "\n";
    exit(1);
}
echo "ok\n";
