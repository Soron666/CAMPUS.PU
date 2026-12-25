import React from 'react'

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'brand' | 'ghost' | 'outline' | 'danger'
  size?: 'sm' | 'md' | 'lg'
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'brand',
  size = 'md',
  className = '',
  children,
  disabled,
  ...props
}) => {
  const baseStyles =
    'inline-flex items-center justify-center rounded-xl font-medium transition-all focus:outline-none focus:ring-2 focus:ring-offset-2 active:scale-95 disabled:opacity-50 disabled:pointer-events-none'
  const variants: Record<string, string> = {
    brand:
      'bg-brand-600 text-white focus:ring-brand-500 hover:bg-brand-700 active:bg-brand-700',
    ghost:
      'bg-transparent text-gray-600 dark:text-gray-300 focus:ring-brand-500 hover:bg-gray-100 dark:hover:bg-gray-700',
    outline:
      'border border-gray-200 dark:border-gray-600 bg-transparent text-gray-700 dark:text-gray-200 focus:ring-brand-500 hover:bg-gray-50 dark:hover:bg-gray-700',
    danger:
      'bg-red-500 text-white focus:ring-red-500 hover:bg-red-600 active:bg-red-600',
  }
  const sizes: Record<string, string> = {
    sm: 'px-3 py-1.5 text-sm',
    md: 'px-4 py-2.5 text-sm',
    lg: 'px-6 py-3 text-base',
  }
  return (
    <button
      className={baseStyles + ' ' + variants[variant] + ' ' + sizes[size] + ' ' + className}
      disabled={disabled}
      {...props}
    >
      {children}
    </button>
  )
}