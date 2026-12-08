<script lang="ts">
	import { Badge } from '#lib/components/ui/badge';
	import { Card, CardContent, CardHeader, CardTitle } from '#lib/components/ui/card';
	import type { Health } from '#lib/api/types';

	let { health }: { health: Health | null } = $props();

	const statusVariants = { ok: 'success', degraded: 'warning', down: 'destructive' } as const;
</script>

<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
	<Card>
		<CardHeader class="pb-2">
			<CardTitle class="text-xs uppercase tracking-wide text-muted-foreground">Status</CardTitle>
		</CardHeader>
		<CardContent>
			<Badge variant={health ? statusVariants[health.status] : 'outline'}>
				{health?.status === 'ok' ? 'OK' : health?.status ?? 'Unknown'}
			</Badge>
		</CardContent>
	</Card>

	<Card>
		<CardHeader class="pb-2">
			<CardTitle class="text-xs uppercase tracking-wide text-muted-foreground">Database</CardTitle>
		</CardHeader>
		<CardContent>
			<Badge variant={health ? (health.database ? 'success' : 'destructive') : 'outline'}>
				{health ? (health.database ? 'Connected' : 'Failed') : 'Unknown'}
			</Badge>
		</CardContent>
	</Card>

	<Card>
		<CardHeader class="pb-2">
			<CardTitle class="text-xs uppercase tracking-wide text-muted-foreground">Device data</CardTitle>
		</CardHeader>
		<CardContent class="text-2xl font-semibold tabular-nums">
			{health ? `${health.devices_fresh}/${health.devices_total}` : '--'}
			<p class="text-xs font-normal text-muted-foreground">updated within 5 minutes</p>
		</CardContent>
	</Card>

	<Card>
		<CardHeader class="pb-2">
			<CardTitle class="text-xs uppercase tracking-wide text-muted-foreground">Maintenance</CardTitle>
		</CardHeader>
		<CardContent>
			<Badge variant={health?.maintenance ? 'warning' : 'outline'}>
				{health ? (health.maintenance ? 'Active' : 'Inactive') : 'Unknown'}
			</Badge>
		</CardContent>
	</Card>
</div>
