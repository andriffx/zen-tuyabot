<script lang="ts">
	import { Badge } from '#lib/components/ui/badge';
	import { Skeleton } from '#lib/components/ui/skeleton';
	import { Card, CardContent, CardHeader, CardTitle } from '#lib/components/ui/card';
	import type { Health } from '#lib/api/types';

	let { health, loading = false }: { health: Health | null; loading?: boolean } = $props();

	const statusVariants = { ok: 'success', degraded: 'warning', down: 'destructive' } as const;
</script>

<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-busy={loading}>
	<Card>
		<CardHeader class="pb-2">
			<CardTitle class="text-xs uppercase tracking-wide text-muted-foreground">Status</CardTitle>
		</CardHeader>
		<CardContent>
			{#if loading}
				<Skeleton class="h-5 w-12 rounded-full" />
			{:else}
				<Badge variant={health ? statusVariants[health.status] : 'outline'}>
					{health?.status === 'ok' ? 'OK' : health?.status ?? 'Unknown'}
				</Badge>
			{/if}
		</CardContent>
	</Card>

	<Card>
		<CardHeader class="pb-2">
			<CardTitle class="text-xs uppercase tracking-wide text-muted-foreground">Database</CardTitle>
		</CardHeader>
		<CardContent>
			{#if loading}
				<Skeleton class="h-5 w-20 rounded-full" />
			{:else}
				<Badge variant={health ? (health.database ? 'success' : 'destructive') : 'outline'}>
					{health ? (health.database ? 'Connected' : 'Failed') : 'Unknown'}
				</Badge>
			{/if}
		</CardContent>
	</Card>

	<Card>
		<CardHeader class="pb-2">
			<CardTitle class="text-xs uppercase tracking-wide text-muted-foreground">Device data</CardTitle>
		</CardHeader>
		<CardContent class="text-2xl font-semibold tabular-nums">
			{#if loading}
				<Skeleton class="h-8 w-12" />
			{:else}
				{health ? `${health.devices_fresh}/${health.devices_total}` : '--'}
			{/if}
			<p class="text-xs font-normal text-muted-foreground">updated within 5 minutes</p>
		</CardContent>
	</Card>

	<Card>
		<CardHeader class="pb-2">
			<CardTitle class="text-xs uppercase tracking-wide text-muted-foreground">Maintenance</CardTitle>
		</CardHeader>
		<CardContent>
			{#if loading}
				<Skeleton class="h-5 w-16 rounded-full" />
			{:else}
				<Badge variant={health?.maintenance ? 'warning' : 'outline'}>
					{health ? (health.maintenance ? 'Active' : 'Inactive') : 'Unknown'}
				</Badge>
			{/if}
		</CardContent>
	</Card>
</div>
