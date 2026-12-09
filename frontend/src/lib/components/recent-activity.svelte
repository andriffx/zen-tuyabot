<script lang="ts">
	import { Card, CardContent, CardHeader, CardTitle } from '#lib/components/ui/card';
	import { Badge } from '#lib/components/ui/badge';
	import { Skeleton } from '#lib/components/ui/skeleton';
	import type { ActivityLog } from '#lib/api/types';
	import { format } from '#lib/format';
	import { describeActivity } from '#lib/log-table';

	let { items = [], loading = false }: { items: ActivityLog[]; loading?: boolean } = $props();
</script>

<Card aria-busy={loading}>
	<CardHeader><CardTitle class="text-base">Recent activity</CardTitle></CardHeader>
	<CardContent>
		{#if loading && items.length === 0}
			<ul class="divide-y" aria-hidden="true">
				{#each Array(3) as _}
					<li class="flex items-start justify-between gap-3 py-2.5">
						<div class="min-w-0 space-y-1">
							<Skeleton class="h-5 w-36 max-w-full" />
							<Skeleton class="h-4 w-52 max-w-full" />
						</div>
						<Skeleton class="h-5 w-14 shrink-0 rounded-full" />
					</li>
				{/each}
			</ul>
		{:else if items.length === 0}
			<p class="text-sm text-muted-foreground">No activity yet.</p>
		{:else}
			<ul class="divide-y">
				{#each items as item (item.id)}
					{@const activity = describeActivity(item)}
					<li class="flex items-start justify-between gap-3 py-2.5 text-sm">
						<div class="min-w-0 space-y-1">
							<div class="font-medium wrap-anywhere">{activity.title}</div>
							<div class="text-xs text-muted-foreground wrap-anywhere">
								{activity.user} · {activity.source} · {format.dateTime(item.created_at)}
							</div>
						</div>
						<Badge variant={activity.statusVariant}>
							{activity.statusLabel}
						</Badge>
					</li>
				{/each}
			</ul>
		{/if}
	</CardContent>
</Card>
