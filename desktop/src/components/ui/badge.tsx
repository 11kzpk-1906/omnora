import type { HTMLAttributes } from 'react'
import { cva, type VariantProps } from 'class-variance-authority'
import { cn } from '../../lib/utils'

const badgeVariants = cva('ui-badge', {
  variants: { variant: { neutral: 'ui-badge-neutral', brand: 'ui-badge-brand', success: 'ui-badge-success', warning: 'ui-badge-warning', danger: 'ui-badge-danger' } },
  defaultVariants: { variant: 'neutral' },
})

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {}
export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />
}
export { badgeVariants }
