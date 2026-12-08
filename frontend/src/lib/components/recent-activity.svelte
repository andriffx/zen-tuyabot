<script lang="ts">
	import { Card, CardContent, CardHeader, CardTitle } from '#lib/components/ui/card';
	import { Badge } from '#lib/components/ui/badge';
	import type { ActivityLog } from '#lib/api/types';
	import { format } from '#lib/format';
	import { describeActivity } from '#lib/log-table';

	let { items = [] }: { items: ActivityLog[] } = $props();
</script>

<Card>
	<CardHeader><CardTitle class="text-base">Recent activity</CardTitle></CardHeader>
	<CardContent>
		{#if items.length === 0}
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
