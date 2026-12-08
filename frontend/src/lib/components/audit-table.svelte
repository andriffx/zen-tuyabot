<script lang="ts">
	import { Badge } from '#lib/components/ui/badge';
	import {
		Select,
		SelectContent,
		SelectItem,
		SelectTrigger,
		SelectValue
	} from '#lib/components/ui/select';

	import { Button } from '#lib/components/ui/button';
	import { Input } from '#lib/components/ui/input';
	import LogTable from '#lib/components/log-table.svelte';
	import { systemApi } from '#lib/api';
	import type { AuditEntry } from '#lib/api/types';
	import { format } from '#lib/format';
	import type { LogQuery } from '#lib/log-table';

	let result = $state('');
	let action = $state('');
	let appliedAction = $state('');
	let actorKind = $state('');
	let detail = $state<AuditEntry | null>(null);

	const columns = [
		{ key: 'at', label: 'Time', class: 'whitespace-nowrap text-xs' },
		{ key: 'actor_label', label: 'Actor', class: 'text-xs' },
		{ key: 'action', label: 'Action', class: 'font-mono text-xs' },
		{ key: 'target_kind', label: 'Target', class: 'text-xs' },
		{ key: 'result', label: 'Result' },
		{ key: 'detail', label: '' }
	];
	const filterKey = $derived(JSON.stringify([result, appliedAction, actorKind]));
	const fetcher = ({ limit, offset }: LogQuery) =>
		systemApi.audit({
			limit, offset, result: result || undefined, action: appliedAction || undefined,
			actor_kind: actorKind || undefined
		});

	const resultOptions = [
		{ value: 'all', label: 'all' },
		{ value: 'ok', label: 'ok' },
		{ value: 'denied', label: 'denied' },
		{ value: 'error', label: 'error' }
	];
	const actorOptions = [
		{ value: 'all', label: 'all' },
		{ value: 'web', label: 'web' },
		{ value: 'telegram', label: 'telegram' },
		{ value: 'api_key', label: 'api_key' },
		{ value: 'system', label: 'system' }
	];

	let actionTimer: ReturnType<typeof setTimeout> | undefined;
	function applyActionFilter() {
		clearTimeout(actionTimer);
		actionTimer = setTimeout(() => (appliedAction = action), 250);
	}

	$effect(() => () => clearTimeout(actionTimer));
</script>

<div class="space-y-3">
	<div class="flex flex-wrap items-end gap-2">
		<label class="flex flex-col gap-1 text-xs">
			<span class="text-muted-foreground">Hasil</span>
			<Select
				type="single"
				items={resultOptions}
				value={result || 'all'}
				onValueChange={(next) => {
					result = next === 'all' ? '' : (next ?? '');
				}}
			>
				<SelectTrigger size="sm" class="min-w-28">
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					{#each resultOptions as option (option.value)}
						<SelectItem value={option.value} label={option.label}>{option.label}</SelectItem>
					{/each}
				</SelectContent>
			</Select>
		</label>

		<label class="flex flex-col gap-1 text-xs">
			<span class="text-muted-foreground">Aktor</span>
			<Select
				type="single"
				items={actorOptions}
				value={actorKind || 'all'}
				onValueChange={(next) => {
					actorKind = next === 'all' ? '' : (next ?? '');
				}}
			>
				<SelectTrigger size="sm" class="min-w-32">
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					{#each actorOptions as option (option.value)}
						<SelectItem value={option.value} label={option.label}>{option.label}</SelectItem>
					{/each}
				</SelectContent>
			</Select>
		</label>

		<label class="flex flex-col gap-1 text-xs">
			<span class="text-muted-foreground">Action</span>
			<Input
				class="h-8 w-40"
				placeholder="mis. access.denied"
				bind:value={action}
				oninput={applyActionFilter}
			/>
		</label>

	</div>

	<LogTable {fetcher} {columns} {filterKey} emptyText="No audit entries match these filters.">
		{#snippet renderCell({ row, column })}
			{#if column === 'at'}
				{format.dateTime(row.at)}
			{:else if column === 'actor_label'}
				{row.actor_label ?? row.actor_kind}
			{:else if column === 'action'}
				{row.action}
			{:else if column === 'target_kind'}
				{row.target_kind ?? '-'}
				{#if row.target_id}
					<span class="font-mono">#{row.target_id}</span>
				{/if}
			{:else if column === 'result'}
				<Badge variant={row.result === 'ok' ? 'success' : row.result === 'denied' ? 'warning' : 'destructive'}>
					{row.result}
				</Badge>
			{:else if column === 'detail'}
				<Button variant="ghost" size="sm" onclick={() => (detail = row)}>Details</Button>
			{/if}
		{/snippet}
	</LogTable>
</div>

<svelte:window
	onkeydown={(event) => {
		if (event.key === 'Escape') detail = null;
	}}
/>

{#if detail}
	<div class="fixed inset-0 z-50 flex justify-end bg-black/40">
		<!-- Backdrop: a real button so Escape and keyboard users have an equivalent. -->
		<button
			type="button"
			class="absolute inset-0 cursor-default"
			aria-label="Close audit details"
			onclick={() => (detail = null)}
		></button>
		<div
			class="relative h-full w-full max-w-md overflow-y-auto bg-background p-5 shadow-xl"
			role="dialog"
			aria-modal="true"
			aria-label="Audit details"
			tabindex="-1"
		>
			<div class="flex items-center justify-between">
				<h3 class="text-base font-semibold">Audit details</h3>
				<Button variant="ghost" size="sm" onclick={() => (detail = null)}>Close</Button>
			</div>
			<dl class="mt-4 space-y-2 text-sm">
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Time</dt>
					<dd>{format.dateTime(detail.at)}</dd>
				</div>
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Aktor</dt>
					<dd>{detail.actor_kind} · {detail.actor_label ?? '-'}</dd>
				</div>
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Action</dt>
					<dd class="font-mono">{detail.action}</dd>
				</div>
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Hasil</dt>
					<dd>{detail.result}</dd>
				</div>
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">IP</dt>
					<dd class="font-mono text-xs">{detail.ip ?? '-'}</dd>
				</div>
				<div class="flex justify-between gap-4">
					<dt class="text-muted-foreground">Request ID</dt>
					<dd class="font-mono text-xs">{detail.request_id ?? '-'}</dd>
				</div>
			</dl>
			{#if detail.details}
				<p class="mt-4 text-xs font-medium text-muted-foreground">Details</p>
				<pre class="mt-1 max-h-96 overflow-auto rounded bg-muted p-3 text-[11px]">{JSON.stringify(
						detail.details,
						null,
						2
					)}</pre>
			{/if}
		</div>
	</div>
{/if}
