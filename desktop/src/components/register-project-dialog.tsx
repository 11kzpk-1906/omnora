import * as Dialog from '@radix-ui/react-dialog'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { registerProject } from '../lib/projects'
import { Button } from './ui/button'

interface RegisterProjectForm {
  path: string
  name: string
}

interface RegisterProjectDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function RegisterProjectDialog({ open, onOpenChange }: RegisterProjectDialogProps) {
  const queryClient = useQueryClient()
  const [serverError, setServerError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<RegisterProjectForm>({ defaultValues: { path: '', name: '' } })

  const mutation = useMutation({
    mutationFn: registerProject,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['dashboard'] })
      await queryClient.invalidateQueries({ queryKey: ['health'] })
      reset()
      setServerError(null)
      onOpenChange(false)
    },
    onError: (error) => {
      setServerError(error instanceof Error ? error.message : 'Registration failed.')
    },
  })

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        if (!mutation.isPending) {
          setServerError(null)
          onOpenChange(next)
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content className="dialog-content" aria-describedby="register-project-desc">
          <Dialog.Title className="dialog-title">Register a project</Dialog.Title>
          <Dialog.Description id="register-project-desc" className="dialog-desc">
            Add an existing local directory to the OMNORA registry. Files are not
            scanned or modified.
          </Dialog.Description>

          <form
            className="dialog-form"
            onSubmit={handleSubmit((values) =>
              mutation.mutate({ path: values.path.trim(), name: values.name.trim() }),
            )}
            noValidate
          >
            <div className="form-field">
              <label htmlFor="register-path">Project path</label>
              <input
                id="register-path"
                type="text"
                placeholder="C:\\path\\to\\project"
                autoComplete="off"
                {...register('path', { required: 'Project path is required.' })}
              />
              {errors.path ? (
                <p className="form-error" role="alert">
                  {errors.path.message}
                </p>
              ) : null}
            </div>

            <div className="form-field">
              <label htmlFor="register-name">
                Display name <span className="form-optional">(optional)</span>
              </label>
              <input
                id="register-name"
                type="text"
                placeholder="Defaults to the folder name"
                autoComplete="off"
                {...register('name')}
              />
            </div>

            {serverError ? (
              <p className="form-error" role="alert">
                {serverError}
              </p>
            ) : null}

            <div className="dialog-actions">
              <Dialog.Close asChild>
                <Button type="button" variant="ghost" disabled={mutation.isPending}>
                  Cancel
                </Button>
              </Dialog.Close>
              <Button type="submit" disabled={mutation.isPending}>
                {mutation.isPending ? 'Registering…' : 'Register project'}
              </Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
