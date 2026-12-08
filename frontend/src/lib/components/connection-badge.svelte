<script lang="ts">
	import { Badge } from '#lib/components/ui/badge';
	import { Tooltip, TooltipContent, TooltipTrigger } from '#lib/components/ui/tooltip';
	import { connectivity } from '#lib/stores/connectivity.svelte';
	import { stream } from '#lib/stores/stream.svelte';

	const realtimeLabel = $derived(stream.sseConnected ? 'Live updates' : 'Live updates disconnected');
	const lastUpdate = $derived(
		stream.lastUpdate ? new Date(stream.lastUpdate).toLocaleTimeString('id-ID') : 'None yet'
	);
</script>

<div class="flex items-center gap-1">
	<Tooltip>
		<TooltipTrigger>
			{#snippet child({ props })}
				<Badge variant={connectivity.apiOnline ? 'success' : 'destructive'} {...props}>
					{connectivity.apiOnline ? 'API online' : 'API offline'}
				</Badge>
			{/snippet}
		</TooltipTrigger>
		<TooltipContent>
			{connectivity.apiOnline ? 'Backend is reachable' : 'Backend is unreachable'}
		</TooltipContent>
	</Tooltip>

	<Tooltip>
		<TooltipTrigger>
			{#snippet child({ props })}
				<Badge variant={stream.sseConnected ? 'success' : 'warning'} {...props}>
					{realtimeLabel}
				</Badge>
			{/snippet}
		</TooltipTrigger>
		<TooltipContent>Last updated: {lastUpdate}</TooltipContent>
	</Tooltip>
</div>
