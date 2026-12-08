<script lang="ts">
	import { Alert, AlertDescription, AlertTitle } from '#lib/components/ui/alert';
	import { Badge } from '#lib/components/ui/badge';
	import { Button } from '#lib/components/ui/button';
	import LogTable from '#lib/components/log-table.svelte';
	import RestoreDialog from '#lib/components/restore-dialog.svelte';
	import { backupApi } from '#lib/api';
	import { ApiError } from '#lib/api/errors';
	import type { BackupRun } from '#lib/api/types';
	import { format } from '#lib/format';
	import { auth } from '#lib/stores/auth.svelte';
	import type { LogQuery } from '#lib/log-table';
	import { toast } from 'svelte-sonner';
	import { DatabaseBackup, Download } from '@lucide/svelte';

	let table: { reload: () => Promise<void> } | undefined = $state();
	let busyId = $state<number | null>(null);
	let creating = $state(false);
	let restoreOpen = $state(false);

	const canCreate = $derived(auth.can('manage_devices'));
	const canRestore = $derived(auth.can('manage_devices'));

	const columns = [
		{ key: 'filename', label: 'File', class: 'font-mono text-xs' },
		{ key: 'kind', label: 'Type' },
		{ key: 'size_bytes', label: 'Size', class: 'text-right' },
		{ key: 'created_at', label: 'Created', class: 'text-xs' },
		{ key: 'action', label: 'Action', class: 'text-right' }
	];

	async function fetcher(query: LogQuery) {
		const { backups, total } = await backupApi.list(query);
		return { items: backups, total };
	}

	async function create() {
		creating = true;
		try {
			const result = await backupApi.create();
			toast.success(`Backup created: ${result.filename}`);
			await table?.reload();
		} catch (failure) {
			toast.error(failure instanceof ApiError ? failure.detail : 'Could not create a backup');
		} finally {
			creating = false;
		}
	}

	async function download(run: BackupRun) {
		busyId = run.id;
		try {
			await backupApi.download(run.id, run.filename);
		} catch (failure) {
			toast.error(failure instanceof ApiError ? failure.detail : 'Could not download the backup');
		} finally {
			busyId = null;
		}
	}

	const kindLabel: Record<BackupRun['kind'], string> = {
		auto: 'automatic',
		manual: 'manual',
		pre_restore: 'pre-restore'
	};

</script>

<div class="space-y-4">
	<div class="flex flex-wrap items-center justify-between gap-2">
		<div>
			<h1 class="text-xl font-semibold">Backup</h1>
			<p class="text-sm text-muted-foreground">
				Backups contain the entire database, including sensitive data.
			</p>
		</div>
		<div class="flex gap-2">
			{#if canCreate}
				<Button onclick={create} disabled={creating}>
					<DatabaseBackup class="size-4" />
					{creating ? 'Creating…' : 'Create backup'}
				</Button>
			{/if}
		</div>
	</div>

	{#if canRestore}
		<Alert>
			<AlertTitle>Restore available</AlertTitle>
			<AlertDescription class="flex flex-wrap items-center justify-between gap-2">
				<span>
					Restoring a backup replaces the database, enables maintenance mode, and ends all sessions.
				</span>
				<Button variant="destructive" size="sm" onclick={() => (restoreOpen = true)}>
					Restore…
				</Button>
			</AlertDescription>
		</Alert>
	{/if}

	<LogTable
		bind:this={table}
		{fetcher}
		{columns}
		emptyText="No backups yet. Scheduled backups run at the interval set in Settings."
	>
		{#snippet renderCell({ row, column })}
			{#if column === 'filename'}
				{row.filename}
			{:else if column === 'kind'}
				<Badge variant={row.kind === 'pre_restore' ? 'outline' : 'secondary'}>{kindLabel[row.kind]}</Badge>
			{:else if column === 'size_bytes'}
				<span class="font-mono">{format.bytes(row.size_bytes)}</span>
			{:else if column === 'created_at'}
				{format.dateTime(row.created_at)}
			{:else if column === 'action'}
				{#if canRestore}
					<Button size="sm" variant="outline" disabled={busyId === row.id} onclick={() => download(row)}>
						<Download class="size-4" />
						Download
					</Button>
				{:else}
					<span class="text-xs text-muted-foreground">Restore permission required</span>
				{/if}
			{/if}
		{/snippet}
	</LogTable>
</div>

<RestoreDialog bind:open={restoreOpen} onRestored={() => table?.reload()} />
