<?php
/**
 * Plugin Name: Local service SEO and speed
 * Description: Title, meta description, canonical, Open Graph and LocalBusiness/Service JSON-LD from site.json, the site styles, and no
 * unused scripts or web fonts for visitors. Must-use plugin, so it survives theme changes.
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

function lsl_data() {
	static $data = null;
	if ( null === $data ) {
		$data = json_decode( (string) file_get_contents( __DIR__ . '/site.json' ), true );
	}
	return $data;
}

function lsl_page() {
	$pages = lsl_data()['pages'];
	if ( is_front_page() ) {
		return $pages['home'];
	}
	$slug = is_page() ? get_post_field( 'post_name', get_queried_object_id() ) : '';
	return isset( $pages[ $slug ] ) ? $pages[ $slug ] : null;
}

/** True inside the Elementor editor's preview, which needs Elementor's own scripts. */
function lsl_in_editor() {
	return isset( $_GET['elementor-preview'] ) || is_user_logged_in();
}

add_filter( 'pre_get_document_title', function ( $title ) {
	$page = lsl_page();
	return $page ? $page['title'] : $title;
}, 20 );

function lsl_business_schema() {
	$site = lsl_data();
	$b    = $site['business'];
	return array(
		'@type'              => 'LocalBusiness',
		'@id'                => $site['public_url'] . '/#business',
		'name'               => $b['name'],
		'description'        => $b['description'],
		'url'                => $site['public_url'] . '/',
		'telephone'          => $b['telephone'],
		'email'              => $b['email'],
		'image'              => lsl_image_url(),
		'priceRange'         => '$$',
		'address'            => array(
			'@type'           => 'PostalAddress',
			'streetAddress'   => $b['street'],
			'addressLocality' => $b['locality'],
			'addressCountry'  => $b['country'],
		),
		'areaServed'         => array_map( function ( $name ) {
			return array( '@type' => 'City', 'name' => $name );
		}, $b['areas'] ),
		'openingHoursSpecification' => array(
			'@type'     => 'OpeningHoursSpecification',
			'dayOfWeek' => $b['days'],
			'opens'     => $b['opens'],
			'closes'    => $b['closes'],
		),
	);
}

/** The share picture: the media library file named in site.json, as a public address. */
function lsl_image_url() {
	$site  = lsl_data();
	$found = get_posts( array( 'post_type' => 'attachment', 'name' => $site['business']['image'], 'numberposts' => 1, 'post_status' => 'inherit' ) );
	if ( ! $found ) {
		return $site['public_url'] . '/';
	}
	return $site['public_url'] . wp_parse_url( wp_get_attachment_url( $found[0]->ID ), PHP_URL_PATH );
}

add_action( 'wp_head', function () {
	$page = lsl_page();
	if ( ! $page ) {
		return;
	}
	$site      = lsl_data();
	$canonical = $site['public_url'] . $page['path'];
	printf( '<meta name="description" content="%s">' . "\n", esc_attr( $page['description'] ) );
	printf( '<link rel="canonical" href="%s">' . "\n", esc_url( $canonical ) );
	if ( ! empty( $page['noindex'] ) ) {
		echo '<meta name="robots" content="noindex">' . "\n";
	}
	$og = array(
		'og:type'        => 'website',
		'og:site_name'   => $site['business']['name'],
		'og:title'       => $page['title'],
		'og:description' => $page['description'],
		'og:url'         => $canonical,
		'og:image'       => lsl_image_url(),
	);
	foreach ( $og as $property => $content ) {
		printf( '<meta property="%s" content="%s">' . "\n", esc_attr( $property ), esc_attr( $content ) );
	}
	$graph = array( lsl_business_schema() );
	if ( ! empty( $page['service'] ) ) {
		$graph[] = array(
			'@type'       => 'Service',
			'name'        => $page['service'],
			'description' => $page['description'],
			'url'         => $canonical,
			'provider'    => array( '@id' => $site['public_url'] . '/#business' ),
			'areaServed'  => $site['business']['areas'],
		);
	}
	echo '<script type="application/ld+json">' . wp_json_encode( array( '@context' => 'https://schema.org', '@graph' => $graph ) ) . '</script>' . "\n";
}, 5 );

remove_action( 'wp_head', 'rel_canonical' );
remove_action( 'wp_head', 'print_emoji_detection_script', 7 );
remove_action( 'wp_print_styles', 'print_emoji_styles' );

// System fonts only: no web font request.
add_filter( 'elementor/frontend/print_google_fonts', '__return_false' );

add_action( 'wp_enqueue_scripts', function () {
	foreach ( array( 'wp-block-library', 'classic-theme-styles', 'global-styles', 'hello-elementor-theme-style', 'hello-elementor-header-footer' ) as $handle ) {
		wp_dequeue_style( $handle );
	}
}, 100 );

// No widget on these pages needs Elementor's front end scripts or jQuery, so visitors do not download them.
add_action( 'wp_print_scripts', 'lsl_drop_scripts', 100 );
add_action( 'wp_print_footer_scripts', 'lsl_drop_scripts', 1 );
function lsl_drop_scripts() {
	if ( is_admin() || lsl_in_editor() ) {
		return;
	}
	foreach ( array( 'elementor-frontend', 'elementor-frontend-modules', 'elementor-webpack-runtime', 'hello-theme-frontend', 'jquery', 'jquery-core', 'jquery-migrate' ) as $handle ) {
		wp_dequeue_script( $handle );
		wp_deregister_script( $handle );
	}
}

// The header and footer containers carry their own tags, so everything between them is the page's main content.
add_filter( 'elementor/frontend/the_content', function ( $content ) {
	$start = strpos( $content, '</header>' );
	$end   = strrpos( $content, '<footer' );
	if ( false === $start || false === $end || $end < $start ) {
		return $content;
	}
	$start += strlen( '</header>' );
	return substr( $content, 0, $start ) . '<main id="content">' . substr( $content, $start, $end - $start ) . '</main>' . substr( $content, $end );
} );

add_action( 'wp_head', function () {
	echo '<style id="lsl-style">' . file_get_contents( __DIR__ . '/site.css' ) . '</style>' . "\n";
}, 100 );
