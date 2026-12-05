<?php
/**
 * Plugin Name: Hreflang x-default
 * Description: Polylang adds an x-default alternate only on the front page and only when the default language is shown in the address. This adds it on every translated page, pointing at the default language version of that page.
 */
add_filter('pll_rel_hreflang_attributes', function (array $hreflangs): array {
    if (isset($hreflangs['x-default']) || !function_exists('pll_default_language')) {
        return $hreflangs;
    }
    $locale = str_replace('_', '-', (string) pll_default_language('locale'));
    $slug = (string) pll_default_language('slug');
    foreach ([$locale, $slug] as $key) {
        if ($key !== '' && isset($hreflangs[$key])) {
            $hreflangs['x-default'] = $hreflangs[$key];
            break;
        }
    }
    return $hreflangs;
});
