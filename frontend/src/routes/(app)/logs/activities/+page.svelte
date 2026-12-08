<script lang="ts">
	import { Badge } from '#lib/components/ui/badge';
	import DeviceFilter from '#lib/components/device-filter.svelte';
	import LogTable from '#lib/components/log-table.svelte';
	import { logsApi } from '#lib/api';
	import { format } from '#lib/format';
	import { describeActivity, type LogQuery } from '#lib/log-table';

	let deviceId = $state<number | null>(null);
	const fetcher = async (query: LogQuery) => {
		const response = await logsApi.activities(query);
		return { ...response, items: response.items.map((row) => ({ ...row, ...describeActivity(row) })) };
	};

	const columns = [
		{ key: 'title', label: 'Activity', class: 'min-w-36 font-medium whitespace-normal wrap-anywhere' },
		{ key: 'user', label: 'Triggered by', class: 'min-w-28 whitespace-normal wrap-anywhere' },
		{ key: 'source', label: 'Source', class: 'whitespace-nowrap' },
		{ key: 'status', label: 'Status' },
		{ key: 'created_at', label: 'Time', class: 'whitespace-nowrap text-xs' },
		{ key: 'message', label: 'Details', class: 'max-w-72 text-xs whitespace-normal wrap-anywhere text-muted-foreground' }
	];
</script>

<div class="space-y-4">
	<div class="flex flex-wrap items-center justify-between gap-2">
		<div>
			<h1 class="text-xl font-semibold">Activity Logs</h1>
			<p class="text-sm text-muted-foreground">Device control activity from the dashboard and Telegram.</p>
		</div>
		<DeviceFilter bind:value={deviceId} />
	</div>

	<LogTable {fetcher} {columns} bind:deviceId emptyText="No device control activity yet.">
		{#snippet renderCell({ row, column })}
			{#if column === 'created_at'}
				{format.dateTime(row.created_at)}
			{:else if column === 'status'}
				<Badge variant={row.statusVariant}>
					{row.statusLabel}
				</Badge>
			{:else}
				{String(row[column] || '—')}
			{/if}
		{/snippet}
	</LogTable>
</div>
