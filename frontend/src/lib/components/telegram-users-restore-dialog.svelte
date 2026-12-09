<script lang="ts">
	import { telegramUsersApi } from '#lib/api';
	import { ApiError } from '#lib/api/errors';
	import { Button } from '#lib/components/ui/button';
	import {
		Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle
	} from '#lib/components/ui/dialog';
	import { Input } from '#lib/components/ui/input';
	import { Label } from '#lib/components/ui/label';
	import { toast } from 'svelte-sonner';

	let { open = $bindable(false), onRestored }: { open?: boolean; onRestored: () => void } = $props();
	let file = $state<File | null>(null);
	let restoring = $state(false);
	let error = $state<string | null>(null);

	$effect(() => {
		if (!open) {
			file = null;
			error = null;
		}
	});

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		if (!file || restoring) return;
		restoring = true;
		error = null;
		try {
			const form = new FormData();
			form.set('file', file);
			const { created, updated, unchanged } = await telegramUsersApi.restore(form);
			toast.success('Telegram users restored', {
				description: `${created} added · ${updated} updated · ${unchanged} unchanged`
			});
			open = false;
			onRestored();
		} catch (failure) {
			error = failure instanceof ApiError ? failure.detail : 'Could not restore Telegram users.';
		} finally {
			restoring = false;
		}
	}
</script>

<Dialog bind:open>
	<DialogContent class="sm:max-w-md">
		<form onsubmit={submit} class="space-y-4">
			<DialogHeader>
				<DialogTitle>Restore Telegram users</DialogTitle>
				<DialogDescription>
					Import a Telegram users backup from Zen Tuyabot. Accounts with matching Telegram IDs
					will be updated. The backup's role slugs must exist in this system.
				</DialogDescription>
			</DialogHeader>
			<div class="space-y-1">
				<Label for="telegram-users-backup-file">JSON backup</Label>
				<Input
					id="telegram-users-backup-file"
					type="file"
					accept=".json,application/json"
					disabled={restoring}
					onchange={(event) => {
						file = event.currentTarget.files?.[0] ?? null;
						error = null;
					}}
				/>
			</div>
			{#if error}<p class="text-sm wrap-anywhere text-destructive" role="alert">{error}</p>{/if}
			<DialogFooter>
				<Button type="button" variant="outline" disabled={restoring} onclick={() => (open = false)}>Cancel</Button>
				<Button type="submit" disabled={!file || restoring}>{restoring ? 'Restoring…' : 'Restore users'}</Button>
			</DialogFooter>
		</form>
	</DialogContent>
</Dialog>
