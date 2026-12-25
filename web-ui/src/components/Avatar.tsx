import React from 'react'

interface AvatarProps {
  src?: string
  label?: string
  size?: 'sm' | 'md' | 'lg'
}

const sizeStyles: Record<string, string> = {
  sm: 'w-6 h-6 text-xs',
  md: 'w-8 h-8 text-sm',
  lg: 'w-10 h-10 text-base',
}

export const Avatar: React.FC<AvatarProps> = ({ src, label = '?', size = 'md' }) => {
  return (
    <div
      className={`flex items-center justify-center rounded-full bg-brand-100 text-brand-700 font-medium border border-brand-200 ${sizeStyles[size]}`}
    >
      {src ? <img src={src} alt="" className="w-full h-full rounded-full object-cover" /> : label.charAt(0).toUpperCase()}
    </div>
  )
}