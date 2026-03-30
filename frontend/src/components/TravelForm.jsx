import React, { useState, useEffect } from 'react'
import './TravelForm.css'

// 翻译文本
const translations = {
  zh: {
    subtitle: '智能旅行规划助手',
    languageLabel: '语言 / Language:',
    requiredInfo: '必要信息',
    optionalInfo: '可选信息',
    searchMode: '搜索模式',
    originCity: '出发城市 *',
    destinationCity: '到达城市 *',
    startDate: '出发时间 *',
    endDate: '返程时间 *',
    people: '出发人数 *',
    budget: '预算 *',
    hotelPreferences: '酒店偏好',
    mustVisit: '必须去的景点',
    foodPreferences: '食物偏好',
    interests: '感兴趣领域',
    deepThinking: '启用深度思考模式（完整搜索）',
    deepThinkingHelp: '启用后将进行更全面的搜索，但可能需要更长时间。不启用时会在搜索到一定长度后截断以加快处理速度。',
    generateItinerary: '✈️ 生成行程单',
    placeholderOrigin: '例如：北京',
    placeholderDestination: '例如：上海',
    placeholderBudget: '例如：5000元',
    placeholderHotel: '例如：四星级以上、靠近景点',
    placeholderMustVisit: '例如：天安门、故宫',
    placeholderFood: '例如：川菜、海鲜',
    placeholderInterests: '例如：文化、历史、军事、自然',
    foodChips: ['豪华大餐', '本地美食'],
    interestChips: ['历史古迹', '网红打卡', '自然风光', '城市景观', '情侣出行', '小孩同行', '老人同行'],
  },
  en: {
    subtitle: 'Intelligent Travel Planning Assistant',
    languageLabel: 'Language:',
    requiredInfo: 'Required Information',
    optionalInfo: 'Optional Information',
    searchMode: 'Search Mode',
    originCity: 'Departure City *',
    destinationCity: 'Destination City *',
    startDate: 'Departure Date *',
    endDate: 'Return Date *',
    people: 'Number of People *',
    budget: 'Budget *',
    hotelPreferences: 'Hotel Preferences',
    mustVisit: 'Must-Visit Attractions',
    foodPreferences: 'Food Preferences',
    interests: 'Interests',
    deepThinking: 'Enable Deep Thinking Mode (Full Search)',
    deepThinkingHelp: 'When enabled, a more comprehensive search will be performed, but it may take longer. When disabled, the search will be truncated at a certain length to speed up processing.',
    generateItinerary: '✈️ Generate Itinerary',
    placeholderOrigin: 'e.g., Beijing',
    placeholderDestination: 'e.g., Shanghai',
    placeholderBudget: 'e.g., 5000 yuan',
    placeholderHotel: 'e.g., 4-star or above, near attractions',
    placeholderMustVisit: 'e.g., Tiananmen Square, Forbidden City',
    placeholderFood: 'e.g., Sichuan cuisine, seafood',
    placeholderInterests: 'e.g., culture, history, military, nature',
    foodChips: ['Fine Dining', 'Local Cuisine'],
    interestChips: ['Historical Sites', 'Instagram Spots', 'Natural Scenery', 'City Views', 'Couple Travel', 'With Children', 'With Elderly'],
  },
}

function TravelForm({ onSubmit, userPreferences, user, onLogout }) {
  const [formData, setFormData] = useState({
    origin_city: '',
    destination_city: '',
    start_date: '',
    end_date: '',
    people: 1,
    budget: '',
    food_preferences: '',
    hotel_preferences: '',
    must_visit: '',
    interests: '',
    deep_thinking: false,
    preferred_language: 'zh', // 默认中文
  })

  // 当用户偏好加载后，自动填充表单
  useEffect(() => {
    if (userPreferences) {
      const prefs = userPreferences

      setFormData(prev => ({
        ...prev,
        // 从偏好中提取填充
        food_preferences: prefs.dining_preferences?.preferred_types?.join('、') || prev.food_preferences,
        hotel_preferences: prefs.accommodation_preferences?.preferred_types?.join('、') || prev.hotel_preferences,
        interests: prefs.travel_style?.preferred_activities?.join('、') || prev.interests,
        budget: prefs.budget_preferences?.average_budget || prev.budget,
      }))
    }
  }, [userPreferences])

  // 获取当前语言的翻译文本
  const t = translations[formData.preferred_language] || translations.zh

  const handleSubmit = (e) => {
    e.preventDefault()

    // 计算天数
    if (formData.start_date && formData.end_date) {
      const start = new Date(formData.start_date)
      const end = new Date(formData.end_date)
      const days = Math.ceil((end - start) / (1000 * 60 * 60 * 24)) + 1
      formData.days = days.toString()
    }

    // 确保所有字段都是字符串类型（后端期望字符串）
    const stringFormData = {
      ...formData,
      people: formData.people.toString(),
      days: formData.days?.toString() || '',
    }

    onSubmit(stringFormData)
  }

  const handleChange = (e) => {
    const { name, value, type, checked } = e.target
    let newFormData = {
      ...formData,
      [name]: type === 'checkbox' ? checked : value
    }
    
    // 如果语言改变，需要处理标签分隔符的改变
    if (name === 'preferred_language' && type !== 'checkbox') {
      const oldLang = formData.preferred_language
      const newLang = value
      
      // 如果从中文切换到英文，需要将中文的"、"替换为", "
      if (oldLang === 'zh' && newLang === 'en') {
        if (newFormData.food_preferences) {
          newFormData.food_preferences = newFormData.food_preferences.replace(/、/g, ', ')
        }
        if (newFormData.interests) {
          newFormData.interests = newFormData.interests.replace(/、/g, ', ')
        }
      }
      // 如果从英文切换到中文，需要将", "替换为"、"
      else if (oldLang === 'en' && newLang === 'zh') {
        if (newFormData.food_preferences) {
          newFormData.food_preferences = newFormData.food_preferences.replace(/, /g, '、')
        }
        if (newFormData.interests) {
          newFormData.interests = newFormData.interests.replace(/, /g, '、')
        }
      }
    }
    
    setFormData(newFormData)
  }
  
  // 处理标签点击（根据当前语言使用不同的分隔符）
  const handleChipClick = (chipType, chip) => {
    const field = chipType === 'food' ? 'food_preferences' : 'interests'
    const current = formData[field] || ''
    const separator = formData.preferred_language === 'zh' ? '、' : ', '
    const items = current ? current.split(separator).map(item => item.trim()).filter(item => item) : []
    const isSelected = items.includes(chip)
    
    let newValue
    if (isSelected) {
      // 移除标签
      newValue = items
        .filter(item => item !== chip)
        .join(separator)
    } else {
      // 添加标签
      newValue = items.length > 0 ? `${items.join(separator)}${separator}${chip}` : chip
    }
    
    setFormData(prev => ({
      ...prev,
      [field]: newValue
    }))
  }

  return (
    <div className="travel-form-container">
      <div className="travel-form-card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <div>
            <h1 className="main-title">✈️ Travel Agent</h1>
            <p className="subtitle">{t.subtitle}</p>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
            {/* 用户信息显示 */}
            {user && (
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.9rem' }}>
                <span style={{ color: '#666' }}>👤 {user.username}</span>
                {onLogout && (
                  <button
                    onClick={onLogout}
                    style={{
                      padding: '4px 12px',
                      fontSize: '0.8rem',
                      background: '#f0f0f0',
                      border: 'none',
                      borderRadius: '4px',
                      cursor: 'pointer',
                      color: '#666'
                    }}
                  >
                    {formData.preferred_language === 'zh' ? '退出' : 'Logout'}
                  </button>
                )}
              </div>
            )}
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <label style={{ fontSize: '0.9rem', color: '#666' }}>{t.languageLabel}</label>
              <select
              name="preferred_language"
              value={formData.preferred_language}
              onChange={handleChange}
              style={{
                padding: '0.4rem 0.8rem',
                borderRadius: '6px',
                border: '1px solid #ddd',
                fontSize: '0.9rem',
                backgroundColor: '#fff',
                cursor: 'pointer'
              }}
            >
              <option value="zh">中文</option>
              <option value="en">English</option>
            </select>
          </div>
        </div>
      </div>

        <form onSubmit={handleSubmit} className="travel-form">
          <div className="form-section">
            <h2>{t.requiredInfo}</h2>
            <div className="form-grid">
              <div className="form-group">
                <label>{t.originCity}</label>
                <input
                  type="text"
                  name="origin_city"
                  value={formData.origin_city}
                  onChange={handleChange}
                  placeholder={t.placeholderOrigin}
                  required
                />
              </div>
              
              <div className="form-group">
                <label>{t.destinationCity}</label>
                <input
                  type="text"
                  name="destination_city"
                  value={formData.destination_city}
                  onChange={handleChange}
                  placeholder={t.placeholderDestination}
                  required
                />
              </div>
              
              <div className="form-group">
                <label>{t.startDate}</label>
                <input
                  type="date"
                  name="start_date"
                  value={formData.start_date}
                  onChange={handleChange}
                  required
                />
              </div>
              
              <div className="form-group">
                <label>{t.endDate}</label>
                <input
                  type="date"
                  name="end_date"
                  value={formData.end_date}
                  onChange={handleChange}
                  required
                />
              </div>
              
              <div className="form-group">
                <label>{t.people}</label>
                <input
                  type="number"
                  name="people"
                  value={formData.people}
                  onChange={handleChange}
                  min="1"
                  max="20"
                  required
                />
              </div>
              
              <div className="form-group">
                <label>{t.budget}</label>
                <input
                  type="text"
                  name="budget"
                  value={formData.budget}
                  onChange={handleChange}
                  placeholder={t.placeholderBudget}
                  required
                />
              </div>
            </div>
          </div>
          
          <div className="form-section">
            <h2>{t.optionalInfo}</h2>
            <div className="form-grid">
              <div className="form-group">
                <label>{t.hotelPreferences}</label>
                <textarea
                  name="hotel_preferences"
                  value={formData.hotel_preferences}
                  onChange={handleChange}
                  placeholder={t.placeholderHotel}
                  rows="3"
                />
              </div>
              
              <div className="form-group">
                <label>{t.mustVisit}</label>
                <textarea
                  name="must_visit"
                  value={formData.must_visit}
                  onChange={handleChange}
                  placeholder={t.placeholderMustVisit}
                  rows="3"
                />
              </div>
              
              <div className="form-group form-group-full-width">
                <label>{t.foodPreferences}</label>
                <div className="chips-container">
                  {t.foodChips.map((chip) => {
                    const separator = formData.preferred_language === 'zh' ? '、' : ', '
                    const isSelected = formData.food_preferences.split(separator).some(item => item.trim() === chip)
                    return (
                      <button
                        key={chip}
                        type="button"
                        className={`chip ${isSelected ? 'chip-selected' : ''}`}
                        onClick={() => handleChipClick('food', chip)}
                      >
                        {chip}
                      </button>
                    )
                  })}
                </div>
                <textarea
                  name="food_preferences"
                  value={formData.food_preferences}
                  onChange={handleChange}
                  placeholder={t.placeholderFood}
                  rows="3"
                />
              </div>
              
              <div className="form-group form-group-full-width">
                <label>{t.interests}</label>
                <div className="chips-container">
                  {t.interestChips.map((chip) => {
                    const separator = formData.preferred_language === 'zh' ? '、' : ', '
                    const isSelected = formData.interests.split(separator).some(item => item.trim() === chip)
                    return (
                      <button
                        key={chip}
                        type="button"
                        className={`chip ${isSelected ? 'chip-selected' : ''}`}
                        onClick={() => handleChipClick('interests', chip)}
                      >
                        {chip}
                      </button>
                    )
                  })}
                </div>
                <textarea
                  name="interests"
                  value={formData.interests}
                  onChange={handleChange}
                  placeholder={t.placeholderInterests}
                  rows="3"
                />
              </div>
            </div>
          </div>
          
          <div className="form-section">
            <h2>{t.searchMode}</h2>
            <div className="checkbox-group">
              <label>
                <input
                  type="checkbox"
                  name="deep_thinking"
                  checked={formData.deep_thinking}
                  onChange={handleChange}
                />
                <span>{t.deepThinking}</span>
              </label>
              <p className="help-text">
                {t.deepThinkingHelp}
              </p>
            </div>
          </div>
          
          <button type="submit" className="submit-button">
            {t.generateItinerary}
          </button>
        </form>
      </div>
    </div>
  )
}

export default TravelForm

