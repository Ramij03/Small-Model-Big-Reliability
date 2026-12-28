<?php
// Puts Chatwoot's chat box on every page of the shop. This is the code that Chatwoot shows for a website inbox.
add_action( 'wp_footer', function () {
	$url   = getenv( 'CHATWOOT_URL' );
	$token = getenv( 'CHATWOOT_WEBSITE_TOKEN' );
	if ( ! $url || ! $token ) {
		return;
	}
	?>
	<script src="<?php echo esc_url( $url ); ?>/packs/js/sdk.js" async onload="window.chatwootSDK.run(<?php echo esc_attr( wp_json_encode( array( 'websiteToken' => $token, 'baseUrl' => $url ) ) ); ?>)"></script>
	<?php
} );
