<?php
/**
 * Plugin Name: Lab, keep an imported news feed on topic
 * Description: The free version of WP RSS Aggregator has no keyword filter (that is a paid add-on), so this uses the importer's own item filter hook. The keywords live in one option (lab_team_keywords, comma separated); an empty option keeps everything, which is how the lab reproduces the problem before the fix.
 */

function lab_team_keywords(): array
{
    $raw = strtolower((string) get_option('lab_team_keywords', ''));
    return array_values(array_filter(array_map('trim', explode(',', $raw)), 'strlen'));
}

// true when the text mentions at least one keyword; no keywords means nothing is filtered
function lab_is_team_text(string $text, array $keywords): bool
{
    if (!$keywords) {
        return true;
    }
    $text = strtolower($text);
    foreach ($keywords as $keyword) {
        if (strpos($text, $keyword) !== false) {
            return true;
        }
    }
    return false;
}

// the importer calls this for every new item; returning null drops it before it is stored
add_filter('wpra.importer.item.filter', function ($item, $source) {
    if ($item === null) {
        return null;
    }
    $text = ($item->getTitle() ?? '') . ' ' . ($item->getExcerpt() ?? '');
    return lab_is_team_text($text, lab_team_keywords()) ? $item : null;
}, 10, 2);

// deletes the stored feed items that no longer match, and returns how many it removed
function lab_prune_off_topic(): int
{
    $keywords = lab_team_keywords();
    $removed = 0;
    $ids = get_posts(['post_type' => 'wprss_feed_item', 'post_status' => 'any', 'numberposts' => -1, 'fields' => 'ids']);
    foreach ($ids as $id) {
        $post = get_post($id);
        if (!lab_is_team_text($post->post_title . ' ' . $post->post_content . ' ' . $post->post_excerpt, $keywords)) {
            wp_delete_post($id, true);
            $removed++;
        }
    }
    return $removed;
}
