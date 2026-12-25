import React from 'react'

interface BadgeProps {
  variant?: 'official' | 'personal' | 'supplied'
  children: React.ReactNode
}

const variantStyles: Record<string, string> = {
  official: 'border-brand-200 bg-brand-50 text-brand-700 dark:border-brand-800 dark:bg-brand-900/20 dark:text-brand-400',
  personal: 'border-green-200 bg-green-50 text-green-700 dark:border-green-800 dark:bg-green-900/20 dark:text-green-400',
  supplied: 'border-orange-200 bg-orange-50 text-orange-700 dark:border-orange-800 dark:bg-orange-900/20 dark:text-orange-400',
}

export const Badge: React.FC<BadgeProps> = ({ variant = 'official', children }) => {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border ${variantStyles[variant]}`}
    >
      {children}
    </span>
  )
}