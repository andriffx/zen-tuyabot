<script lang="ts">
	import { Button } from '#lib/components/ui/button';
	import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '#lib/components/ui/card';
	import { auth } from '#lib/stores/auth.svelte';

	let retrying = $state(false);

	async function retry() {
		retrying = true;
		try {
			const outcome = await auth.hydrate();
			if (outcome === 'ready' || outcome === 'login') {
				window.location.reload();
			}
		} finally {
			retrying = false;
		}
	}
</script>

<div class="flex min-h-svh items-center justify-center p-6">
	<Card class="w-full max-w-md">
		<CardHeader>
			<CardTitle>Backend is unreachable</CardTitle>
			<CardDescription>
				Make sure the Zen Tuyabot backend is running and reachable, then try again.
			</CardDescription>
		</CardHeader>
		<CardContent class="space-y-4">
			<dl class="space-y-1 text-sm">
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Endpoint</dt>
					<dd class="font-mono text-xs">{window.location.origin}/api/health</dd>
				</div>
				{#if auth.error}
					<div class="flex justify-between gap-4">
						<dt class="text-muted-foreground">Message</dt>
						<dd class="text-right">{auth.error}</dd>
					</div>
				{/if}
			</dl>
			<Button onclick={retry} disabled={retrying}>
				{retrying ? 'Retrying…' : 'Try again'}
			</Button>
		</CardContent>
	</Card>
</div>
