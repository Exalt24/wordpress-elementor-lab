<?php
// For the static exports of this lab: a request carrying the header loads just the plugins it names.
if ( isset( $_SERVER['HTTP_X_EXPORT_PLUGINS'] ) ) {
	add_filter( 'option_active_plugins', function ( $plugins ) {
		$keep = explode( ',', $_SERVER['HTTP_X_EXPORT_PLUGINS'] );
		return array_values( array_filter( $plugins, function ( $file ) use ( $keep ) { return in_array( dirname( $file ), $keep, true ); } ) );
	} );
}
